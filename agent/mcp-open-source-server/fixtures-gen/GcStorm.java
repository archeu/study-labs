import java.util.ArrayList;
import java.util.List;

/** 造一份真实的 GC 日志：模拟“按月导出”一次把 412,883 行读进内存，连做 3 次。 */
public class GcStorm {
    public static void main(String[] args) throws Exception {
        List<byte[]> rows = new ArrayList<>();
        for (int round = 1; round <= 3; round++) {
            for (int i = 0; i < 412_883; i++) {
                rows.add(new byte[120]);          // 一行订单大约这么大
            }
            Thread.sleep(300);
            rows.clear();                         // 导出完成，整批变成垃圾
        }
    }
}
