package labs.observability.postmortem_full_loop;

import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.Semaphore;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 用同一个诱因重放一次事故，验证改进项。
 *
 * <p>诱因：券库被一个长事务卡住，券服务每次 Try 从 5 ms 变成 2000 ms。券服务只有 8 个工作线程（相当于它的连接池）。
 * 订单服务有 20 个请求线程、50 个排队位（相当于缩小版的 Tomcat maxThreads 和 acceptCount），排满就直接拒绝。
 * 每秒来 150 单，60% 用券（先调券、再调库存），40% 不用券（只调库存），持续 10 秒。
 *
 * <p>四组配置：
 * <ul>
 *   <li>N 平时：券服务 5 ms，事故当时的客户端配置（超时 3000 ms，重试 1 次）</li>
 *   <li>A 事故当时：券服务 2000 ms，超时 3000 ms，重试 1 次，没有隔离</li>
 *   <li>B 只改超时和重试：超时 300 ms，不重试，没有隔离</li>
 *   <li>C 再加舱壁：超时 300 ms，不重试，调券最多同时 5 个，满了立刻失败</li>
 * </ul>
 *
 * 用法（在 java/ 下）：mvn -q -pl observability/postmortem-full-loop compile exec:java
 *   -Dexec.mainClass=labs.observability.postmortem_full_loop.ReplayLab [-Dexec.args="A C"]
 * 还可以覆盖参数，作用于选中的每一组：-Dexec.args="B timeout=100"、"C bulkhead=15"、"C rate=300"、"N timeout=100"
 */
public class ReplayLab {

    static int RATE = 150;                // 每秒多少单（可用 rate=300 覆盖）
    static final int SECONDS = 10;        // 压多久
    static final int ORDER_THREADS = 20;  // 订单服务请求线程
    static final int ORDER_QUEUE = 50;    // 订单服务排队位
    static final int DOWNSTREAM_WORKERS = 8;

    static final class Config {
        final String id, name; int couponMs, timeoutMs, retries, bulkhead;
        Config(String id, String name, int couponMs, int timeoutMs, int retries, int bulkhead) {
            this.id = id; this.name = name; this.couponMs = couponMs; this.timeoutMs = timeoutMs; this.retries = retries; this.bulkhead = bulkhead;
        }
    }

    static final AtomicInteger COUPON_SENT = new AtomicInteger(); // 订单服务一共发出去多少次调券（含重试）

    static final Config[] CONFIGS = {
            new Config("N", "平时", 5, 3000, 1, 0),
            new Config("A", "事故当时", 2000, 3000, 1, 0),
            new Config("B", "只改超时和重试", 2000, 300, 0, 0),
            new Config("C", "再加舱壁", 2000, 300, 0, 5),
    };

    /** 假的下游服务：固定数量的工作线程，每个请求睡 serviceMs。 */
    static final class Downstream {
        final HttpServer server; final ExecutorService workers; final AtomicInteger arrivals = new AtomicInteger();
        Downstream(int serviceMs) throws IOException {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 2000);
            workers = Executors.newFixedThreadPool(DOWNSTREAM_WORKERS);
            server.createContext("/", ex -> {
                arrivals.incrementAndGet();
                try {
                    Thread.sleep(serviceMs);
                    byte[] ok = "ok".getBytes("UTF-8");
                    ex.sendResponseHeaders(200, ok.length);
                    try (OutputStream o = ex.getResponseBody()) { o.write(ok); }
                } catch (InterruptedException | IOException e) {
                    ex.close();
                }
            });
            server.setExecutor(workers);
            server.start();
        }
        String url() { return "http://127.0.0.1:" + server.getAddress().getPort() + "/"; }
        void stop() { server.stop(0); workers.shutdownNow(); }
    }

    static final class Result {
        final boolean coupon, ok; final long ms; final String why;
        Result(boolean coupon, boolean ok, long ms, String why) { this.coupon = coupon; this.ok = ok; this.ms = ms; this.why = why; }
    }

    static void call(String url, int timeoutMs) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(timeoutMs);
        c.setReadTimeout(timeoutMs);
        try (InputStream in = c.getInputStream()) {
            while (in.read() != -1) { /* 读完，连接可复用 */ }
        }
    }

    public static void main(String[] args) throws Exception {
        List<String> pick = new ArrayList<>();
        java.util.Map<String, Integer> over = new java.util.HashMap<>();
        for (String a : args) for (String s : a.split("[ ,]+")) {
            if (s.isEmpty()) continue;
            if (s.contains("=")) { String[] kv = s.split("=", 2); over.put(kv[0], Integer.parseInt(kv[1])); }
            else pick.add(s.toUpperCase(Locale.ROOT));
        }
        if (over.containsKey("rate")) RATE = over.get("rate");
        for (Config c : CONFIGS) {
            if (over.containsKey("timeout")) c.timeoutMs = over.get("timeout");
            if (over.containsKey("retries")) c.retries = over.get("retries");
            if (over.containsKey("bulkhead")) c.bulkhead = over.get("bulkhead");
            if (over.containsKey("coupon")) c.couponMs = over.get("coupon");
        }
        System.out.printf(Locale.ROOT, "每秒 %d 单 × %d 秒，60%% 用券；订单服务 %d 线程 + %d 排队位；下游各 %d 个工作线程%n%n",
                RATE, SECONDS, ORDER_THREADS, ORDER_QUEUE, DOWNSTREAM_WORKERS);
        for (Config c : CONFIGS) if (pick.isEmpty() || pick.contains(c.id)) run(c);
    }

    static void run(Config cfg) throws Exception {
        Downstream coupon = new Downstream(cfg.couponMs);
        Downstream inventory = new Downstream(5);
        ThreadPoolExecutor orderPool = new ThreadPoolExecutor(ORDER_THREADS, ORDER_THREADS, 0, TimeUnit.MILLISECONDS,
                new ArrayBlockingQueue<Runnable>(ORDER_QUEUE));
        Semaphore bulkhead = cfg.bulkhead > 0 ? new Semaphore(cfg.bulkhead) : null;
        ConcurrentLinkedQueue<Result> results = new ConcurrentLinkedQueue<>();
        AtomicInteger peakActive = new AtomicInteger();
        int total = RATE * SECONDS;
        COUPON_SENT.set(0);
        CountDownLatch done = new CountDownLatch(total);

        Thread sampler = new Thread(() -> {
            while (!Thread.currentThread().isInterrupted()) {
                peakActive.accumulateAndGet(orderPool.getActiveCount(), Math::max);
                try { Thread.sleep(20); } catch (InterruptedException e) { return; }
            }
        });
        sampler.setDaemon(true);
        sampler.start();

        long start = System.nanoTime();
        for (int i = 0; i < total; i++) {
            long due = start + i * 1_000_000_000L / RATE;
            long wait = due - System.nanoTime();
            if (wait > 0) TimeUnit.NANOSECONDS.sleep(wait);
            final boolean useCoupon = i % 5 < 3;
            final long t0 = System.nanoTime();
            try {
                orderPool.execute(() -> {
                    String why = null;
                    try {
                        if (useCoupon) why = callCoupon(coupon.url(), cfg, bulkhead);
                        if (why == null) call(inventory.url(), 1000);
                    } catch (IOException e) {
                        why = "库存调用失败";
                    }
                    results.add(new Result(useCoupon, why == null, (System.nanoTime() - t0) / 1_000_000, why));
                    done.countDown();
                });
            } catch (RejectedExecutionException e) {
                results.add(new Result(useCoupon, false, 0, "排队位满，直接拒绝"));
                done.countDown();
            }
        }
        done.await(60, TimeUnit.SECONDS);
        sampler.interrupt();
        orderPool.shutdownNow();
        coupon.stop();
        inventory.stop();
        report(cfg, results, coupon.arrivals.get(), peakActive.get());
    }

    /** 返回 null 表示调券成功，否则返回失败原因。 */
    static String callCoupon(String url, Config cfg, Semaphore bulkhead) {
        if (bulkhead != null && !bulkhead.tryAcquire()) return "舱壁满，立刻失败";
        try {
            for (int attempt = 0; attempt <= cfg.retries; attempt++) {
                try {
                    COUPON_SENT.incrementAndGet();
                    call(url, cfg.timeoutMs);
                    return null;
                } catch (SocketTimeoutException e) {
                    // 超时，按配置重试
                } catch (IOException e) {
                    return "券调用出错";
                }
            }
            return "券调用超时";
        } finally {
            if (bulkhead != null) bulkhead.release();
        }
    }

    static void report(Config cfg, ConcurrentLinkedQueue<Result> results, int couponArrivals, int peakActive) {
        System.out.printf(Locale.ROOT, "[%s] %s：券服务 %d ms，超时 %d ms，重试 %d 次，%s%n", cfg.id, cfg.name, cfg.couponMs,
                cfg.timeoutMs, cfg.retries, cfg.bulkhead > 0 ? "舱壁 " + cfg.bulkhead : "没有隔离");
        for (boolean couponOrders : new boolean[]{false, true}) {
            List<Long> okMs = new ArrayList<>(), failMs = new ArrayList<>(); // failMs 不含直接被拒绝的
            java.util.Map<String, Integer> whys = new java.util.TreeMap<>();
            int n = 0;
            for (Result r : results) {
                if (r.coupon != couponOrders) continue;
                n++;
                if (r.ok) okMs.add(r.ms);
                else {
                    if (r.ms > 0 || !r.why.startsWith("排队位满")) failMs.add(r.ms);
                    whys.merge(r.why, 1, Integer::sum);
                }
            }
            System.out.printf(Locale.ROOT, "  %s %4d 单：成功 %5.1f%%，成功的 p99 %5d ms；没被拒绝、但失败的平均等了 %5d ms  %s%n",
                    couponOrders ? "用券  " : "不用券", n, n == 0 ? 0 : okMs.size() * 100.0 / n, p99(okMs), avg(failMs),
                    whys.isEmpty() ? "" : whys.toString());
        }
        int sent = COUPON_SENT.get();
        System.out.printf(Locale.ROOT, "  订单服务发出调券 %d 次，券服务开始处理 %d 次%s；订单服务线程峰值 %d / %d%n%n",
                sent, couponArrivals, couponArrivals < sent ? "（其余还在它的队列里，客户端已经放弃）" : "", peakActive, ORDER_THREADS);
    }

    static long p99(List<Long> v) {
        if (v.isEmpty()) return 0;
        Collections.sort(v);
        return v.get(Math.min(v.size() - 1, (int) Math.ceil(v.size() * 0.99) - 1));
    }

    static long avg(List<Long> v) {
        long s = 0;
        for (long x : v) s += x;
        return v.isEmpty() ? 0 : s / v.size();
    }
}
