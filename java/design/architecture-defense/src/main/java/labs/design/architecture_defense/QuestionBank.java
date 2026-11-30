package labs.design.architecture_defense;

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
import java.util.Random;

/**
 * 答辩前的追问题库检查。
 *
 * <p>读 docs/question-bank.md 的表格，检查三件事：每个主题三层都有题（1 为什么、2 代价和证据、3 换条件）；
 * 每道题都有提纲；证据是学习笔记里存在的页面，写“推演”的单独列出来，答的时候要讲清“没测过，我会这样测”。
 * 加 --draw=5 随机抽 5 道练习（--seed 固定顺序）。
 *
 * 用法（在 java/ 下）：mvn -q -pl design/architecture-defense compile exec:java
 *   -Dexec.mainClass=labs.design.architecture_defense.QuestionBank
 *   [-Dexec.args="--notes=/path/to/study-notes --draw=5 --seed=16"]
 */
public class QuestionBank {

    static final class Q {
        final String id, topic, question, outline, evidence; final int level;
        Q(String[] c) { id = c[0]; topic = c[1]; level = Integer.parseInt(c[2]); question = c[3]; outline = c[4]; evidence = c[5]; }
    }

    /** 按显示宽度补空格：中文算 2 格。 */
    static String pad(String s, int width) {
        int w = 0;
        for (char ch : s.toCharArray()) w += ch > 0x2000 ? 2 : 1;
        StringBuilder b = new StringBuilder(s);
        for (int i = w; i < width; i++) b.append(' ');
        return b.toString();
    }

    public static void main(String[] args) throws IOException {
        Path notes = null; int draw = 0; long seed = System.nanoTime();
        for (String a : args) {
            if (a.startsWith("--notes=")) notes = Paths.get(a.substring(8));
            if (a.startsWith("--draw=")) draw = Integer.parseInt(a.substring(7));
            if (a.startsWith("--seed=")) seed = Long.parseLong(a.substring(7));
        }
        Path bank = Files.exists(Paths.get("docs", "question-bank.md")) ? Paths.get("docs", "question-bank.md")
                : Paths.get("design", "architecture-defense", "docs", "question-bank.md");
        List<Q> qs = new ArrayList<>();
        for (String l : Files.readAllLines(bank, StandardCharsets.UTF_8)) {
            if (!l.startsWith("| ") || l.startsWith("| id") || l.startsWith("|---")) continue;
            String[] cells = l.substring(2, l.length() - 2).split(" \\| ", -1);
            if (cells.length == 6) qs.add(new Q(cells));
        }

        System.out.println("== 覆盖：每个主题三层各几道");
        Map<String, int[]> cover = new LinkedHashMap<>();
        for (Q q : qs) cover.computeIfAbsent(q.topic, k -> new int[4])[q.level]++;
        int gaps = 0;
        System.out.println("     " + pad("主题", 14) + " 1 为什么  2 证据  3 换条件");
        for (Map.Entry<String, int[]> e : cover.entrySet()) {
            int[] c = e.getValue();
            boolean ok = c[1] > 0 && c[2] > 0 && c[3] > 0;
            if (!ok) gaps++;
            System.out.printf(Locale.ROOT, "   %s %s %6d %7d %8d%s%n", ok ? "✓" : "✗", pad(e.getKey(), 14), c[1], c[2], c[3], ok ? "" : "  缺一层");
        }

        System.out.println("== 证据");
        int pages = 0, guesses = 0, missing = 0;
        for (Q q : qs) {
            if (q.outline.trim().isEmpty()) { missing++; System.out.println("   ✗ " + q.id + " 没有提纲"); }
            if (q.evidence.equals("推演")) { guesses++; System.out.println("   ! " + q.id + "（" + q.topic + "，第 " + q.level + " 层）只有推演：" + q.question); continue; }
            pages++;
            if (notes != null && !Files.exists(notes.resolve(q.evidence))) { missing++; System.out.println("   ✗ " + q.id + " 的证据页不存在：" + q.evidence); }
        }
        System.out.printf(Locale.ROOT, "   %d 道题，%d 道有页面撑腰，%d 道只有推演%s%n", qs.size(), pages, guesses,
                notes == null ? "（没给 --notes，没检查页面是否存在）" : "，页面都核对过");

        System.out.println();
        System.out.println(gaps == 0 && missing == 0 ? "题库可以用了。只有推演的题，答的时候先说“没测过”，再说你会怎么测。"
                : "题库还有 " + (gaps + missing) + " 处要补。");

        if (draw > 0) {
            System.out.println();
            System.out.println("== 抽 " + draw + " 道练习（每道 2 分钟内答完，答完再看提纲）");
            List<Q> pool = new ArrayList<>(qs);
            Random r = new Random(seed);
            for (int i = 0; i < draw && !pool.isEmpty(); i++) {
                Q q = pool.remove(r.nextInt(pool.size()));
                System.out.printf(Locale.ROOT, "   %d. [%s · 第 %d 层] %s%n", i + 1, q.topic, q.level, q.question);
            }
        }
    }
}
