import com.sun.management.HotSpotDiagnosticMXBean;
import java.lang.management.GarbageCollectorMXBean;
import java.lang.management.ManagementFactory;
import java.lang.ref.WeakReference;
import java.nio.ByteBuffer;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicReference;

public final class BloodyProbe {
    private static volatile Object escaped;
    private static final int CHILDREN = 65537;

    private static void check(boolean ok, String why) {
        if (!ok) throw new AssertionError(why);
    }

    private static final class Node {
        final int id;
        final byte[] bytes;
        Node next;
        Node(int id) {
            this.id = id;
            this.bytes = new byte[65 + (id & 127)];
            check(bytes[1] == 0 && bytes[bytes.length - 1] == 0, "dirty array");
            bytes[0] = (byte) id;
        }
    }

    private static long collections() {
        long n = 0;
        for (GarbageCollectorMXBean gc : ManagementFactory.getGarbageCollectorMXBeans())
            n += Math.max(0, gc.getCollectionCount());
        return n;
    }

    static WeakReference<Object> discardedCycle() {
        Node a = new Node(1), b = new Node(2);
        a.next = b;
        b.next = a;
        return new WeakReference<Object>(a);
    }

    private static void churn(int lane) {
        Node[] ring = new Node[257];
        for (int i = 0; i < 65000; ++i) {
            int id = i * 4 + lane;
            int k = i % ring.length;
            Node old = ring[k];
            if (old != null) {
                check(old.id == id - 4 * ring.length, "stale id");
                check(old.bytes[0] == (byte) old.id, "stale payload");
            }
            ring[k] = new Node(id);
            if ((i & 511) == 0) {
                byte[] pressure = new byte[131072];
                pressure[65536] = (byte) lane;
                escaped = pressure;
            }
        }
        escaped = ring;
    }

    public static void main(String[] args) throws Exception {
        String expected = args[0].equals("8") ? "1.8" : args[0];
        check(expected.equals(System.getProperty("java.specification.version")), "wrong JDK");
        HotSpotDiagnosticMXBean vm = ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class);
        check("false".equals(vm.getVMOption("UseTLAB").getValue()), "TLAB enabled");
        check("true".equals(vm.getVMOption("UseSerialGC").getValue()), "wrong collector");
        long before = collections();
        Node[] graph = new Node[CHILDREN];
        for (int i = 0; i < graph.length; ++i) {
            if (i % 3 == 0) graph[i] = new Node(i);
        }
        for (int i = 0; i < CHILDREN; i += 3)
            graph[i].next = graph[i + 3 < CHILDREN ? i + 3 : 0];
        int identity = System.identityHashCode(graph[0]);
        WeakReference<Object> weak = discardedCycle();
        ByteBuffer direct = ByteBuffer.allocateDirect(1024 * 1024);
        for (int i = 0; i < direct.capacity(); i += 8)
            direct.putLong(i, ~(0x1122334455667788L + i));
        System.gc();
        // Keep old-to-young edges across subsequent minor and full collections.
        Node replacement = new Node(3);
        replacement.next = graph[6];
        graph[0].next = graph[3] = replacement;

        AtomicReference<Throwable> failed = new AtomicReference<Throwable>();
        CountDownLatch start = new CountDownLatch(1);
        Thread[] threads = new Thread[4];
        for (int lane = 0; lane < threads.length; ++lane) {
            final int id = lane;
            threads[lane] = new Thread(() -> {
                try { start.await(); churn(id); }
                catch (Throwable t) { failed.compareAndSet(null, t); }
            });
            threads[lane].start();
        }
        start.countDown();
        for (Thread t : threads) t.join();
        if (failed.get() != null) throw new AssertionError("worker failed", failed.get());

        for (int i = 0; i < 4; ++i) System.gc();
        check(weak.get() == null, "unreachable cycle retained");
        check(System.identityHashCode(graph[0]) == identity, "hash changed after moving");
        Node cursor = graph[0];
        for (int i = 0; i < CHILDREN; ++i) {
            if (i % 3 == 0) {
                check(cursor == graph[i] && cursor.id == i && cursor.bytes[0] == (byte)i,
                      "graph corrupted");
                cursor = cursor.next;
            } else check(graph[i] == null, "null reference changed");
        }
        check(cursor == graph[0], "cycle broken");
        for (int i = 0; i < direct.capacity(); i += 8)
            check(direct.getLong(i) == ~(0x1122334455667788L + i), "native data changed");
        long cycles = collections() - before;
        check(cycles > 5, "no allocation-driven collections");
        System.out.println("PASS heap java=" + expected + " collections=" + cycles);
    }
}
