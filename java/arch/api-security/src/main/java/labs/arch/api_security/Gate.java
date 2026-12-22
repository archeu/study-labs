package labs.arch.api_security;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 接口门口的三道检查：签名 → 时间窗 → 一次性编号（nonce）。
 * 编号存在内存里，用来看清逻辑；多台机器要放 Redis：SET nonce:{key}:{nonce} 1 NX PX {ttl}。
 */
public class Gate {
    public static final long WINDOW = 5 * 60_000L;

    public boolean checkSign = true, checkTime = true, checkNonce = true;
    /** 编号要记多久。时间戳允许快 5 分钟也允许慢 5 分钟，所以要记两个窗口那么长。 */
    public long nonceTtl = 2 * WINDOW;
    /** 故意写错：先看有没有，再写进去，分成两步。 */
    public boolean nonceTwoSteps = false;
    /** 故意写错：先记编号，再验签名。 */
    public boolean nonceFirst = false;

    /** 服务器的时钟。实验里手动拨，不用真等 6 分钟。 */
    public volatile long now;

    private final Map<String, String> secrets;
    private final Map<String, Long> seen = new ConcurrentHashMap<String, Long>();

    public Gate(Map<String, String> secrets, long now) {
        this.secrets = secrets;
        this.now = now;
    }

    /** 放行返回 null，否则返回拒绝的原因。 */
    public String check(Req r) {
        String secret = secrets.get(r.key);
        if (secret == null) {
            return "401 不认识的 key";
        }
        if (nonceFirst && checkNonce && !firstTime(r)) {
            return "401 编号用过了";
        }
        if (checkSign && !Sign.same(Sign.hmac(secret, Sign.canonical(r)), r.sign)) {
            return "401 签名不对";
        }
        if (checkTime && Math.abs(now - r.ts) > WINDOW) {
            return "401 请求过期了";
        }
        if (!nonceFirst && checkNonce && !firstTime(r)) {
            return "401 编号用过了";
        }
        return null;
    }

    private boolean firstTime(Req r) {
        String k = r.key + ":" + r.nonce;
        Long expireAt = seen.get(k);
        if (expireAt != null && expireAt <= now) {
            seen.remove(k, expireAt);                       // 模拟 Redis 的过期
        }
        if (nonceTwoSteps) {
            boolean absent = !seen.containsKey(k);
            Thread.yield();                                 // 两步之间，别的线程可能插进来
            seen.put(k, now + nonceTtl);
            return absent;
        }
        return seen.putIfAbsent(k, now + nonceTtl) == null; // 一步完成，等于 Redis 的 SET NX
    }
}
