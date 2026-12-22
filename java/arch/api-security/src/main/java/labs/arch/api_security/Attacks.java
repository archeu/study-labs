package labs.arch.api_security;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/** 对着自己这个进程里的假交易所，把每种打法各打一遍，再打开对应的防护打一遍。 */
public class Attacks {
    static final long T0 = 1_800_000_000_000L;
    static final String SECRET = "s3cret-of-u1";
    static final String BODY = "{\"clientId\":\"w-1\",\"to\":\"U1-bank\",\"amount\":100}";

    static Gate gate() {
        Map<String, String> m = new HashMap<String, String>();
        m.put("key-u1", SECRET);
        return new Gate(m, T0);
    }

    static Req legit(long ts, String nonce) {
        return Sign.sign(SECRET, "POST", "/v1/withdraw", BODY, "key-u1", ts, nonce);
    }

    /** 过了门口，才真的提现。 */
    static String call(Gate g, Store s, Req r) throws Exception {
        String no = g.check(r);
        if (no != null) {
            return no;
        }
        int amount = Integer.parseInt(r.body.replaceAll(".*\"amount\":(\\d+).*", "$1"));
        String clientId = r.body.replaceAll(".*\"clientId\":\"([^\"]+)\".*", "$1");
        return s.withdraw("U1", clientId, amount);
    }

    public static void main(String[] args) throws Exception {
        try (Store s = new Store()) {
            injection(s);
            idor(s);
            tamper(s);
            replay(s);
            clockAndTtl(s);
            race(s);
            order(s);
            glue();
            rawBody();
            retry(s);
        }
    }

    static void injection(Store s) throws Exception {
        System.out.println("== 1 注入：U1 查自己的 BTC 订单");
        String or = "BTC' OR '1'='1", union = "x' UNION SELECT 0, secret, 0 FROM api_key --";
        System.out.println("  正常                 " + s.badFind("U1", "BTC"));
        System.out.println("  symbol = " + or + "      拼接 → " + s.badFind("U1", or).size() + " 条，所有人的订单都出来了");
        System.out.println("  symbol = x' UNION SELECT …     拼接 → " + s.badFind("U1", union));
        System.out.println("  同样两段，换成问号    → " + s.find("U1", or) + " " + s.find("U1", union));
        try {
            s.list("U1", "(SELECT secret FROM api_key LIMIT 1)");
        } catch (IllegalArgumentException e) {
            System.out.println("  排序字段走白名单      → " + e.getMessage());
        }
    }

    static void idor(Store s) throws Exception {
        System.out.println("== 2 越权：U1 登录后，把地址里的订单号从 1001 往后加");
        int bad = 0, ok = 0;
        for (int id = 1001; id <= 1006; id++) {
            bad += s.badGet(id).size();
            ok += s.get("U1", id).size();
        }
        System.out.println("  WHERE id = ?                  看到 " + bad + " 条");
        System.out.println("  WHERE id = ? AND user_id = ?  看到 " + ok + " 条，别人的一律当作不存在");
    }

    static void tamper(Store s) throws Exception {
        System.out.println("== 3 篡改：中间人把金额 100 改成 9900");
        Req evil = legit(T0, "n-1").withBody(BODY.replace("100", "9900"));
        Gate g = gate();
        g.checkSign = g.checkTime = g.checkNonce = false;
        System.out.println("  只认 key     → " + call(g, s, evil));
        System.out.println("  验签名       → " + call(gate(), s, evil));
        s.clearWithdraw();
    }

    static void replay(Store s) throws Exception {
        System.out.println("== 4 重放：一个字不改，同一个请求发 3 次");
        Req r = legit(T0, "n-1");
        Gate g = gate();
        g.checkTime = g.checkNonce = false;
        for (int i = 0; i < 3; i++) {
            call(g, s, r);
        }
        System.out.println("  只验签名                → 提了 " + s.withdrawn()[0] + " 次，共 " + s.withdrawn()[1]);
        s.clearWithdraw();

        g = gate();
        g.checkNonce = false;
        for (int i = 0; i < 3; i++) {
            call(g, s, r);
        }
        g.now = T0 + 6 * 60_000;
        System.out.println("  签名 + 时间窗 5 分钟    → 窗口内提了 " + s.withdrawn()[0] + " 次；6 分钟后再发：" + call(g, s, r));
        System.out.println("     把时间戳也改新        → " + call(g, s, r.withTs(g.now)));
        s.clearWithdraw();

        g = gate();
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < 3; i++) {
            out.append(call(g, s, r)).append(" | ");
        }
        System.out.println("  签名 + 时间窗 + 编号    → " + out);
        s.clearWithdraw();
    }

    static void clockAndTtl(Store s) throws Exception {
        System.out.println("== 5 编号记多久：客户端的钟快 4 分钟，请求先用一次，6 分钟后重放");
        for (long ttl : new long[] {Gate.WINDOW, 2 * Gate.WINDOW}) {
            Gate g = gate();
            g.nonceTtl = ttl;
            Req r = legit(T0 + 4 * 60_000, "n-1");
            String first = call(g, s, r);
            g.now = T0 + 6 * 60_000;
            System.out.println("  编号记 " + ttl / 60_000 + " 分钟   → 第一次 " + first + "；6 分钟后 " + call(g, s, r));
            s.clearWithdraw();
        }
    }

    static void race(final Store s) throws Exception {
        System.out.println("== 6 同一个请求，32 个线程同时重放，重复 200 轮");
        for (boolean two : new boolean[] {true, false}) {
            int extra = 0, worst = 1;
            for (int round = 0; round < 200; round++) {
                final Gate g = gate();
                g.nonceTwoSteps = two;
                final Req r = legit(T0, "n-" + round);
                final AtomicInteger pass = new AtomicInteger();
                final CountDownLatch go = new CountDownLatch(1);
                ExecutorService pool = Executors.newFixedThreadPool(32);
                for (int i = 0; i < 32; i++) {
                    pool.execute(new Runnable() {
                        @Override
                        public void run() {
                            try {
                                go.await();
                            } catch (InterruptedException e) {
                                return;
                            }
                            if (g.check(r) == null) {
                                pass.incrementAndGet();
                            }
                        }
                    });
                }
                go.countDown();
                pool.shutdown();
                pool.awaitTermination(10, TimeUnit.SECONDS);
                if (pass.get() > 1) {
                    extra++;
                    worst = Math.max(worst, pass.get());
                }
            }
            System.out.println("  " + (two ? "先查再写（两步）" : "putIfAbsent（一步）") + "  → " + extra + " 轮放进来不止一个，最多一轮 " + worst + " 个");
        }
    }

    static void order(Store s) throws Exception {
        System.out.println("== 7 先记编号还是先验签：攻击者拿真请求的编号，配一个假签名抢先发");
        for (boolean first : new boolean[] {true, false}) {
            Gate g = gate();
            g.nonceFirst = first;
            Req real = legit(T0, "n-1");
            String fake = g.check(real.withSign("00"));
            System.out.println("  " + (first ? "先记编号" : "先验签名") + "  → 假请求 " + fake + "；真请求 " + call(g, s, real));
            s.clearWithdraw();
        }
    }

    static void glue() {
        System.out.println("== 8 待签名串不加分隔：把值直接连起来");
        System.out.println("  to=U1  amount=1000 → " + Sign.hmac(SECRET, "U1" + "1000").substring(0, 16) + "…");
        System.out.println("  to=U11 amount=000  → " + Sign.hmac(SECRET, "U11" + "000").substring(0, 16) + "…   一模一样");
        System.out.println("  中间加换行         → " + Sign.hmac(SECRET, "U1\n1000").substring(0, 16) + "…  对  " + Sign.hmac(SECRET, "U11\n000").substring(0, 16) + "…");
    }

    static void rawBody() {
        System.out.println("== 9 先解析成对象再转回 JSON 去验签");
        String again = "{\"amount\":100,\"clientId\":\"w-1\",\"to\":\"U1-bank\"}";
        Req r = legit(T0, "n-1");
        System.out.println("  用收到的原始字节   → " + (gate().check(r) == null ? "通过" : "不通过"));
        System.out.println("  字段顺序变了的 JSON → " + gate().check(r.withBody(again)));
    }

    static void retry(Store s) throws Exception {
        System.out.println("== 10 不是攻击：客户端超时了，自己重试同一笔提现");
        Gate g = gate();
        call(g, s, legit(T0, "n-1"));
        System.out.println("  原样重发           → " + call(g, s, legit(T0, "n-1")));
        call(g, s, legit(T0 + 1000, "n-2"));
        System.out.println("  换新编号重签       → 提了 " + s.withdrawn()[0] + " 次");
        s.uniqueClientId();
        g = gate();
        String a = call(g, s, legit(T0, "n-1")), b = call(g, s, legit(T0 + 1000, "n-2"));
        System.out.println("  再加唯一键 clientId → " + a + "；" + b + "；提了 " + s.withdrawn()[0] + " 次");
    }
}
