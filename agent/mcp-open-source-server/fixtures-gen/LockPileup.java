import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** 造一份真实的线程 dump：导出线程拿着锁不放，8 个请求线程排队等它。 */
public class LockPileup {
    static final Object EXPORT_LOCK = new Object();

    public static void main(String[] args) throws Exception {
        new Thread(() -> { synchronized (EXPORT_LOCK) { sleep(120_000); } }, "export-worker-1").start();
        Thread.sleep(200);
        for (int i = 1; i <= 8; i++) {
            new Thread(() -> { synchronized (EXPORT_LOCK) { } }, "http-nio-8080-exec-" + i).start();
        }
        ExecutorService pool = Executors.newFixedThreadPool(4);   // 空闲线程：WAITING (parking)
        for (int i = 0; i < 4; i++) pool.submit(() -> { });
        sleep(120_000);
    }

    static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException e) { } }
}
