package labs.arch.api_security;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** 签名：把请求里“谁都不许改”的部分拼成一段文字，用只有双方知道的密钥算一个摘要。 */
public class Sign {

    /** 待签名串：每样一行。少放一样，那一样就能被人改；不加换行分隔，两样之间就能挪位置。 */
    public static String canonical(Req r) {
        return r.method + "\n" + r.path + "\n" + r.ts + "\n" + r.nonce + "\n" + sha256(r.bodyBytes());
    }

    public static String hmac(String secret, String text) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return hex(mac.doFinal(text.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    /** 客户端：拼好请求，签上名。 */
    public static Req sign(String secret, String method, String path, String body, String key, long ts, String nonce) {
        Req bare = new Req(method, path, body, key, ts, nonce, "");
        return bare.withSign(hmac(secret, canonical(bare)));
    }

    /** 比较签名不用 equals：equals 遇到第一个不同的字节就返回，耗时会透露猜对了几位。 */
    public static boolean same(String a, String b) {
        return MessageDigest.isEqual(a.getBytes(StandardCharsets.US_ASCII), b.getBytes(StandardCharsets.US_ASCII));
    }

    static String sha256(byte[] data) {
        try {
            return hex(MessageDigest.getInstance("SHA-256").digest(data));
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder(b.length * 2);
        for (byte x : b) {
            sb.append(Character.forDigit((x >> 4) & 15, 16)).append(Character.forDigit(x & 15, 16));
        }
        return sb.toString();
    }
}
