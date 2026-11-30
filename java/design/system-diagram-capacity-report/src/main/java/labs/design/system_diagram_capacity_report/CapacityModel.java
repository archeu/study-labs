package labs.design.system_diagram_capacity_report;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 逐站容量模型：读 stops.csv，把每一站换算成“每秒能扛多少单”，取同步站里最小的那个当整条链路的容量，
 * 热点行和异步站单独说，最后写出一页容量报告。
 *
 * <pre>
 * 容量（单/秒）= 单实例拐点 × 实例数 × 安全水位 ÷ 每单调用次数
 * 峰值利用率   = 目标峰值 × 每单调用次数 ÷（单实例拐点 × 实例数）
 * </pre>
 *
 * 用法（在 java/ 下）：mvn -q -pl design/system-diagram-capacity-report compile exec:java
 *   -Dexec.mainClass=labs.design.system_diagram_capacity_report.CapacityModel -Dexec.args="--hot=0.5"
 * 参数都可省，默认值见 defaults()；加 --write 把报告写进 docs/capacity-report.md。
 */
public class CapacityModel {

    static final class Stop {
        String no, name, callsExpr, scale, source;
        double knee, calls, capacity, util;
        int instances;
        boolean async;
    }

    static Map<String, Double> defaults() {
        Map<String, Double> p = new LinkedHashMap<>();
        p.put("peak", 500.0);    // 目标峰值，单/秒
        p.put("browse", 10.0);   // 每单伴随的浏览请求
        p.put("hit", 0.98);      // 商品缓存命中率
        p.put("coupon", 0.6);    // 用券比例
        p.put("hot", 0.05);      // 最热 SKU 占订单的比例
        p.put("water", 0.65);    // 安全水位
        p.put("peakMinutes", 10.0); // 峰值持续多少分钟（算异步积压）
        return p;
    }

    public static void main(String[] args) throws IOException {
        Map<String, Double> p = defaults();
        // 在 java/ 下用 mvn exec:java 跑时，工作目录是 java/；在模块目录里跑时是模块目录
        Path csv = Files.exists(Paths.get("stops.csv")) ? Paths.get("stops.csv")
                : Paths.get("design", "system-diagram-capacity-report", "stops.csv");
        boolean write = false;
        for (String a : args) {
            if (a.equals("--write")) { write = true; continue; }
            if (a.startsWith("--csv=")) { csv = Paths.get(a.substring(6)); continue; }
            String[] kv = a.replaceFirst("^--", "").split("=", 2);
            if (!p.containsKey(kv[0])) throw new IllegalArgumentException("不认识的参数：" + a);
            p.put(kv[0], Double.parseDouble(kv[1]));
        }
        List<Stop> stops = load(csv);
        String report = analyse(stops, p);
        System.out.print(report);
        if (write) {
            Path base = csv.toAbsolutePath().getParent();
            Path out = base.resolve("docs").resolve("capacity-report.md");
            Files.createDirectories(out.getParent());
            Files.write(out, report.getBytes(StandardCharsets.UTF_8));
            System.out.println("\n已写出 " + out);
        }
    }

    static List<Stop> load(Path csv) throws IOException {
        List<Stop> list = new ArrayList<>();
        for (String line : Files.readAllLines(csv, StandardCharsets.UTF_8)) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] f = line.split(",", -1);
            Stop s = new Stop();
            s.no = f[0]; s.name = f[1]; s.knee = Double.parseDouble(f[2]); s.instances = Integer.parseInt(f[3]);
            s.callsExpr = f[4]; s.scale = f[5]; s.async = f[6].equalsIgnoreCase("Y"); s.source = f[7];
            list.add(s);
        }
        return list;
    }

    static String analyse(List<Stop> stops, Map<String, Double> p) {
        double peak = p.get("peak"), water = p.get("water");
        Stop worst = null;
        for (Stop s : stops) {
            s.calls = new Expr(s.callsExpr, p).eval();
            double perSecond = s.knee * s.instances;
            s.capacity = s.calls <= 0 ? Double.POSITIVE_INFINITY : perSecond * water / s.calls;
            s.util = peak * s.calls / perSecond;
            if (!s.async && (worst == null || s.capacity < worst.capacity)) worst = s;
        }
        StringBuilder b = new StringBuilder();
        b.append("# 交易靶场容量报告（模型输出）\n\n");
        b.append(String.format(Locale.ROOT, "前提：目标峰值 %.0f 单/秒，每单伴随浏览 %.0f 次，商品缓存命中率 %.0f%%，用券 %.0f%%，最热 SKU 占 %.0f%%，安全水位 %.0f%%。%n%n",
                peak, p.get("browse"), p.get("hit") * 100, p.get("coupon") * 100, p.get("hot") * 100, water * 100));
        b.append("| 站 | 部件 | 每单调用 | 单实例拐点 | 实例 | 峰值利用率 | 容量（单/秒） | 扩容方式 | 来源 |\n");
        b.append("|---|---|---:|---:|---:|---:|---:|---|---|\n");
        for (Stop s : stops) {
            b.append(String.format(Locale.ROOT, "| %s | %s%s | %.2f | %.0f | %d | %.0f%%%s | %s | %s | %s |%n",
                    s.no, s.name, s.async ? "（异步）" : "", s.calls, s.knee, s.instances, s.util * 100,
                    s.util > water ? " ⚠" : "", fmt(s.capacity), s.scale, s.source));
        }
        b.append("\n## 结论\n\n");
        b.append(String.format(Locale.ROOT, "1. 同步链路按 %.0f%% 水位能扛 **%s 单/秒**，瓶颈是「%s」（第 %s 站，扩容方式：%s）。%n",
                water * 100, fmt(worst.capacity), worst.name, worst.no, worst.scale));
        if (worst.capacity >= peak) {
            b.append(String.format(Locale.ROOT, "2. 目标峰值 %.0f 单/秒：够，余量 %.0f%%。%n", peak, (worst.capacity / peak - 1) * 100));
        } else {
            // 不够时把所有低于目标的同步站都列出来：只扩最窄的那一站，瓶颈会换到下一站
            List<Stop> short_ = new ArrayList<>();
            for (Stop s : stops) if (!s.async && s.capacity < peak) short_.add(s);
            short_.sort((x, y) -> Double.compare(x.capacity, y.capacity));
            StringBuilder names = new StringBuilder();
            for (Stop s : short_) names.append(names.length() == 0 ? "" : "、").append("「").append(s.name).append("」").append(fmt(s.capacity));
            b.append(String.format(Locale.ROOT, "2. 目标峰值 %.0f 单/秒：不够，差 %.0f 单/秒。低于目标的站有 %d 个，从窄到宽：%s%s%n",
                    peak, peak - worst.capacity, short_.size(), names, short_.size() > 1 ? "；只扩第一个，瓶颈会换到下一个。" : "。"));
        }
        // 限流阈值：整条下单路由按“能加机器的站”里最窄的那个定；热点行单独按 SKU 限，不拖累别的商品
        Stop worstScalable = null;
        for (Stop s : stops)
            if (!s.async && !s.scale.equals("加不了") && (worstScalable == null || s.capacity < worstScalable.capacity)) worstScalable = s;
        b.append(String.format(Locale.ROOT, "3. 网关「下单」路由的限流阈值建议 %d 单/秒（取「%s」的容量、向下取整到 10），副本数一变就重算。%n",
                (int) (Math.floor(worstScalable.capacity / 10) * 10), worstScalable.name));
        if (worst.scale.equals("加不了")) {
            double perSku = Math.floor(worst.knee * water / 2); // 每个 SKU 订单改这一行两次：Try 和 Confirm
            b.append(String.format(Locale.ROOT, "   瓶颈是一个 SKU 的一行，不要把整条下单路由压到 %s：在 order-svc 里按 skuId 做热点参数限流（网关拿不到请求体里的 skuId），这个 SKU 每秒最多放 %.0f 单。%n",
                    fmt(worst.capacity), perSku));
        }
        int n = 4;
        for (Stop s : stops) {
            if (!s.async && s.scale.equals("加不了")) {
                b.append(String.format(Locale.ROOT, "%d. 「%s」加机器没用：一行同时只能被一个事务改，上限约 %.0f 次/秒；按现在最热 SKU 占 %.0f%% 算，全站到 %s 单/秒时这一行就到水位%s。%n",
                        n++, s.name, s.knee, p.get("hot") * 100, fmt(s.capacity),s == worst ? "，它就是现在的瓶颈：要换扣法（Redis 预扣、库存分桶）" : ""));
            }
        }
        double minutes = p.get("peakMinutes");
        for (Stop s : stops) {
            if (!s.async) continue;
            double in = peak * s.calls, out = s.knee * s.instances;
            if (in <= out) {
                b.append(String.format(Locale.ROOT, "%d. 「%s」是异步站，峰值时进 %.0f 条/秒、能处理 %.0f 条/秒，不积压。%n", n++, s.name, in, out));
            } else {
                double backlog = (in - out) * minutes * 60;
                double normalIn = in / 10; // 峰值过后回到平时的十分之一
                double drainMin = backlog / (out - normalIn) / 60;
                b.append(String.format(Locale.ROOT, "%d. 「%s」是异步站，峰值时每秒多进 %.0f 条，%.0f 分钟峰值后积压 %.0f 条，回到平时流量后约 %.0f 分钟追平；下单不受影响，但这段时间里它的结果是旧的。%n",
                        n++, s.name, in - out, minutes, backlog, drainMin));
            }
        }
        return b.toString();
    }

    static String fmt(double v) {
        return Double.isInfinite(v) ? "不限" : String.format(Locale.ROOT, "%.0f", v);
    }

    /** 每单调用次数的表达式：数字、变量、+ - * / 和括号。 */
    static final class Expr {
        final String s; final Map<String, Double> vars; int i;
        Expr(String s, Map<String, Double> vars) { this.s = s.replace(" ", ""); this.vars = vars; }
        double eval() {
            double v = sum();
            if (i != s.length()) throw new IllegalArgumentException("表达式写错了：" + s);
            return v;
        }
        double sum() {
            double v = product();
            while (i < s.length() && (s.charAt(i) == '+' || s.charAt(i) == '-')) {
                char op = s.charAt(i++);
                v = op == '+' ? v + product() : v - product();
            }
            return v;
        }
        double product() {
            double v = atom();
            while (i < s.length() && (s.charAt(i) == '*' || s.charAt(i) == '/')) {
                char op = s.charAt(i++);
                v = op == '*' ? v * atom() : v / atom();
            }
            return v;
        }
        double atom() {
            char c = s.charAt(i);
            if (c == '(') { i++; double v = sum(); i++; return v; }
            int start = i;
            if (Character.isDigit(c) || c == '.') {
                while (i < s.length() && (Character.isDigit(s.charAt(i)) || s.charAt(i) == '.')) i++;
                return Double.parseDouble(s.substring(start, i));
            }
            while (i < s.length() && Character.isLetter(s.charAt(i))) i++;
            String name = s.substring(start, i);
            Double v = vars.get(name);
            if (v == null) throw new IllegalArgumentException("不认识的变量：" + name);
            return v;
        }
    }
}
