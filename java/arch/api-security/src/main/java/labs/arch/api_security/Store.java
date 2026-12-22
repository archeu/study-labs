package labs.arch.api_security;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** 订单、密钥、提现三张表，H2 内存库。带 bad 的方法是故意写错的，只在这个实验里用。 */
public class Store implements AutoCloseable {
    private final Connection c;

    public Store() throws SQLException {
        c = DriverManager.getConnection("jdbc:h2:mem:lab;DB_CLOSE_DELAY=-1");
        Statement s = c.createStatement();
        s.execute("DROP ALL OBJECTS");
        s.execute("CREATE TABLE orders(id INT PRIMARY KEY, user_id VARCHAR(10), symbol VARCHAR(20), amount INT)");
        s.execute("INSERT INTO orders VALUES (1001,'U1','BTC',300),(1002,'U1','ETH',50),(1003,'U2','BTC',9000),"
                + "(1004,'U2','SOL',700),(1005,'U3','BTC',20),(1006,'U3','ETH',4000)");
        s.execute("CREATE TABLE api_key(k VARCHAR(20), secret VARCHAR(40))");
        s.execute("INSERT INTO api_key VALUES ('key-u1','s3cret-of-u1'),('key-u2','s3cret-of-u2')");
        s.execute("CREATE TABLE withdraw(id INT AUTO_INCREMENT, user_id VARCHAR(10), client_id VARCHAR(40), amount INT)");
        s.close();
    }

    // ---------- 注入 ----------

    public List<String> badFind(String user, String symbol) throws SQLException {
        Statement s = c.createStatement();
        return rows(s.executeQuery("SELECT id, symbol, amount FROM orders WHERE user_id = '" + user + "' AND symbol = '" + symbol + "'"));
    }

    public List<String> find(String user, String symbol) throws SQLException {
        PreparedStatement p = c.prepareStatement("SELECT id, symbol, amount FROM orders WHERE user_id = ? AND symbol = ?");
        p.setString(1, user);
        p.setString(2, symbol);
        return rows(p.executeQuery());
    }

    /** 列名不能用问号，只能从自己写死的几个里挑。 */
    private static final Map<String, String> SORT = new LinkedHashMap<String, String>();

    static {
        SORT.put("time", "id");
        SORT.put("amount", "amount DESC");
    }

    public List<String> list(String user, String sort) throws SQLException {
        String by = SORT.get(sort);
        if (by == null) {
            throw new IllegalArgumentException("400 只能按 " + SORT.keySet() + " 排");
        }
        PreparedStatement p = c.prepareStatement("SELECT id, symbol, amount FROM orders WHERE user_id = ? ORDER BY " + by);
        p.setString(1, user);
        return rows(p.executeQuery());
    }

    // ---------- 越权 ----------

    public List<String> badGet(int id) throws SQLException {
        PreparedStatement p = c.prepareStatement("SELECT id, symbol, amount FROM orders WHERE id = ?");
        p.setInt(1, id);
        return rows(p.executeQuery());
    }

    /** 归属写进 WHERE：不是你的，和不存在一个样。 */
    public List<String> get(String loginUser, int id) throws SQLException {
        PreparedStatement p = c.prepareStatement("SELECT id, symbol, amount FROM orders WHERE id = ? AND user_id = ?");
        p.setInt(1, id);
        p.setString(2, loginUser);
        return rows(p.executeQuery());
    }

    // ---------- 提现 ----------

    public void uniqueClientId() throws SQLException {
        Statement s = c.createStatement();
        s.execute("DELETE FROM withdraw");
        s.execute("CREATE UNIQUE INDEX uk_client ON withdraw(user_id, client_id)");
        s.close();
    }

    public synchronized String withdraw(String user, String clientId, int amount) throws SQLException {
        PreparedStatement p = c.prepareStatement("INSERT INTO withdraw(user_id, client_id, amount) VALUES (?, ?, ?)");
        p.setString(1, user);
        p.setString(2, clientId);
        p.setInt(3, amount);
        try {
            p.executeUpdate();
            return "200 已提现 " + amount;
        } catch (SQLException e) {
            if (e.getErrorCode() == 23505) {
                return "200 这笔做过了，返回上次的结果";
            }
            throw e;
        }
    }

    public synchronized int[] withdrawn() throws SQLException {
        ResultSet r = c.createStatement().executeQuery("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM withdraw");
        r.next();
        return new int[] {r.getInt(1), r.getInt(2)};
    }

    public synchronized void clearWithdraw() throws SQLException {
        c.createStatement().execute("DELETE FROM withdraw");
    }

    private static List<String> rows(ResultSet r) throws SQLException {
        List<String> out = new ArrayList<String>();
        while (r.next()) {
            out.add(Arrays.asList(r.getString(1), r.getString(2), r.getString(3)).toString());
        }
        return out;
    }

    @Override
    public void close() throws SQLException {
        c.close();
    }
}
