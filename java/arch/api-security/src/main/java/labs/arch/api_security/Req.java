package labs.arch.api_security;

import java.nio.charset.StandardCharsets;

/** 一个请求。不起网络，中间人能看到、能改、能存下来再发的，就是这几样。 */
public class Req {
    public final String method, path, body, key;
    public final long ts;
    public final String nonce, sign;

    public Req(String method, String path, String body, String key, long ts, String nonce, String sign) {
        this.method = method;
        this.path = path;
        this.body = body;
        this.key = key;
        this.ts = ts;
        this.nonce = nonce;
        this.sign = sign;
    }

    public byte[] bodyBytes() {
        return body.getBytes(StandardCharsets.UTF_8);
    }

    /** 中间人只改报文体，其他原样留着。 */
    public Req withBody(String newBody) {
        return new Req(method, path, newBody, key, ts, nonce, sign);
    }

    /** 中间人改时间戳，想让旧请求看着像新的。 */
    public Req withTs(long newTs) {
        return new Req(method, path, body, key, newTs, nonce, sign);
    }

    public Req withSign(String s) {
        return new Req(method, path, body, key, ts, nonce, s);
    }
}
