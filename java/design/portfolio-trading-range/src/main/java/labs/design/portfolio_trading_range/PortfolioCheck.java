package labs.design.portfolio_trading_range;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 靶场仓库公开前的体检：陌生人照着 README 能不能 30 分钟跑起来。
 *
 * <p>只认 range-skeleton/compose.yaml 里那种写法（两格缩进、一个服务一段），不是通用的 YAML 解析器。
 * 检查七件事：README 的必备小节；雷表每行有触发命令和排障链接；每个服务有 healthcheck 和 mem_limit；
 * 数据库的健康检查走 TCP；depends_on 都等 service_healthy；镜像不用 latest；还剩几处 TODO；各档位内存合计。
 *
 * 用法（在 java/ 下）：mvn -q -pl design/portfolio-trading-range compile exec:java
 *   -Dexec.mainClass=labs.design.portfolio_trading_range.PortfolioCheck [-Dexec.args="--budget=6144"]
 */
public class PortfolioCheck {

    static final class Service {
        final String name; String image = ""; String profile = "核心"; String healthTest = null; int memMb = 0;
        final List<String> dependsBad = new ArrayList<>(); int dependsOk = 0;
        Service(String name) { this.name = name; }
    }

    static int problems = 0;

    public static void main(String[] args) throws IOException {
        int budget = 6144;   // 8 GB 笔记本，系统和浏览器占掉两三 GB 后留给容器的（估算）
        for (String a : args) if (a.startsWith("--budget=")) budget = Integer.parseInt(a.substring(9));
        Path dir = Files.exists(Paths.get("range-skeleton")) ? Paths.get("range-skeleton")
                : Paths.get("design", "portfolio-trading-range", "range-skeleton");
        List<String> readme = Files.readAllLines(dir.resolve("README.md"), StandardCharsets.UTF_8);
        List<String> compose = Files.readAllLines(dir.resolve("compose.yaml"), StandardCharsets.UTF_8);

        System.out.println("== README");
        for (String h : Arrays.asList("## 30 分钟跑起来", "## 档位", "## 架构", "## 雷表", "## 许可证")) {
            check(readme.stream().anyMatch(l -> l.startsWith(h)), "有小节「" + h.substring(3) + "」");
        }
        check(readme.size() > 2 && !readme.get(2).trim().isEmpty() && !readme.get(2).startsWith("#"), "标题下面第一段就是一句话说明");
        int mines = 0, minesOk = 0;
        boolean inTable = false;
        for (String l : readme) {
            if (l.startsWith("## 雷表")) inTable = true; else if (l.startsWith("## ")) inTable = false;
            if (inTable && l.startsWith("| J")) {
                mines++;
                if (l.contains("`make mine-") && l.contains("https://study.ainiya.de/")) minesOk++;
                else System.out.println("   ✗ 这一行缺触发命令或排障链接：" + l.substring(0, Math.min(40, l.length())));
            }
        }
        check(mines > 0 && mines == minesOk, "雷表 " + mines + " 行，每行都有触发命令和排障记录");

        System.out.println("== compose.yaml");
        Map<String, Service> services = parse(compose);
        int todo = 0;
        for (String l : compose) if (l.contains("TODO")) todo++;
        for (Service s : services.values()) {
            List<String> miss = new ArrayList<>();
            if (s.healthTest == null) miss.add("没有 healthcheck");
            if (s.memMb == 0) miss.add("没有 mem_limit");
            if (s.healthTest != null && (s.healthTest.contains("mysqladmin") || s.healthTest.contains("pg_isready"))
                    && !s.healthTest.contains("127.0.0.1")) miss.add("数据库健康检查没走 TCP（初始化时只开 socket，会提前变 healthy）");
            if (!s.dependsBad.isEmpty()) miss.add("depends_on 没等 healthy：" + s.dependsBad);
            if (s.image.endsWith(":latest") || (!s.image.startsWith("${") && !s.image.contains(":"))) miss.add("镜像没钉版本：" + s.image);
            if (miss.isEmpty()) System.out.printf(Locale.ROOT, "   ✓ %-14s %-4s %5d MB%n", s.name, s.profile, s.memMb);
            else { problems++; System.out.printf(Locale.ROOT, "   ✗ %-14s %s%n", s.name, String.join("；", miss)); }
        }
        if (todo > 0) { problems++; System.out.println("   ✗ 还有 " + todo + " 处 TODO（多半是健康检查只写了个样子）"); }

        System.out.println("== 内存：各档位的 mem_limit 合计，对照预算 " + budget + " MB");
        Map<String, Integer> byProfile = new LinkedHashMap<>();
        for (Service s : services.values()) byProfile.merge(s.profile, s.memMb, Integer::sum);
        int core = byProfile.getOrDefault("核心", 0), all = 0;
        for (int v : byProfile.values()) all += v;
        for (Map.Entry<String, Integer> e : byProfile.entrySet()) {
            int total = e.getKey().equals("核心") ? core : core + e.getValue();
            String label = e.getKey().equals("核心") ? "核心" : "核心 + " + e.getKey();
            System.out.printf(Locale.ROOT, "   %s %-12s %6d MB（%.1f GB）%s%n", total <= budget ? "✓" : "✗", label, total, total / 1024.0,
                    total <= budget ? "" : "  超预算：8 GB 的笔记本开这一档会换页甚至 OOM，README 的档位表要写明");
        }
        System.out.printf(Locale.ROOT, "   %s %-12s %6d MB（%.1f GB）%s%n", all <= budget ? "✓" : "!", "全部", all, all / 1024.0,
                all <= budget ? "" : "  只给 16 GB 以上的机器，默认别开");
        System.out.println();
        System.out.println(problems == 0 ? "体检通过。" : "体检发现 " + problems + " 处要改。");
    }

    static void check(boolean ok, String what) {
        System.out.println((ok ? "   ✓ " : "   ✗ ") + what);
        if (!ok) problems++;
    }

    /** 两格缩进的服务名、四格缩进的键；depends_on 下面六格缩进是依赖名，八格是 condition。 */
    static Map<String, Service> parse(List<String> lines) {
        Map<String, Service> m = new LinkedHashMap<>();
        Pattern svc = Pattern.compile("^  ([a-z][a-z0-9-]*):\\s*$");
        Service cur = null;
        boolean inServices = false, inDepends = false, inHealth = false;
        String lastDep = null;
        for (String raw : lines) {
            String l = raw.replaceAll("\\s+#.*$", "");
            if (l.trim().isEmpty() || l.trim().startsWith("#")) continue;
            if (l.startsWith("services:")) { inServices = true; continue; }
            if (!inServices) continue;
            Matcher mm = svc.matcher(l);
            if (mm.matches()) { cur = new Service(mm.group(1)); m.put(cur.name, cur); inDepends = inHealth = false; continue; }
            if (cur == null) continue;
            String t = l.trim();
            if (l.startsWith("    ") && !l.startsWith("     ")) {   // 四格缩进：服务的键
                inDepends = t.startsWith("depends_on:");
                inHealth = t.startsWith("healthcheck:");
                if (t.startsWith("<<: *app")) cur.healthTest = "（继承 x-app 的 actuator 就绪检查）";
                if (t.startsWith("image:")) cur.image = t.substring(6).trim();
                if (t.startsWith("profiles:")) cur.profile = t.replaceAll("profiles:\\s*\\[(.*)]", "$1").trim();
                if (t.startsWith("mem_limit:")) cur.memMb = Integer.parseInt(t.replaceAll("\\D", ""));
                continue;
            }
            if (inHealth && t.startsWith("test:")) cur.healthTest = t;
            if (inDepends) {
                if (t.startsWith("- ")) cur.dependsBad.add(t.substring(2) + "（列表写法 = 只等容器启动）");
                else if (t.endsWith(":") && !t.startsWith("condition")) lastDep = t.substring(0, t.length() - 1);
                else if (t.startsWith("condition:")) {
                    if (t.contains("service_healthy")) cur.dependsOk++;
                    else cur.dependsBad.add(lastDep + "（" + t + "）");
                }
            }
        }
        return m;
    }
}
