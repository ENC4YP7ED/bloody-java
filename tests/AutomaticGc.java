import java.lang.management.GarbageCollectorMXBean;
import java.lang.management.ManagementFactory;
import java.lang.reflect.Array;

/** Exercise automatic collection while a live monitor protects a changing graph. */
public final class AutomaticGc {
    private static volatile Object escape;
    private static final Object monitor = new Object();
    private static final int LANES = 127;

    private static final class Entry implements Cloneable {
        int id;
        int[][] rows;

        Entry(int id) {
            this.id = id;
            rows = (int[][]) Array.newInstance(int.class, 2, 32 + (id & 255));
            if (rows[0][31] != 0 || rows[1][rows[1].length - 1] != 0)
                throw new AssertionError("Dirty array");
            rows[0][0] = id;
            rows[1][31] = ~id;
        }

        Entry copy() throws CloneNotSupportedException {
            Entry clone = (Entry) super.clone();
            if (clone == this || clone.rows != rows) throw new AssertionError("Bad shallow clone");
            clone.rows = rows.clone();
            clone.rows[0] = rows[0].clone();
            rows[0][0] = -1;
            return clone;
        }

        void verify(int expected) {
            if (id != expected || rows[0][0] != expected || rows[1][31] != ~expected)
                throw new AssertionError("Lost object or array data");
        }
    }

    private static long count() {
        long result = 0;
        for (GarbageCollectorMXBean gc : ManagementFactory.getGarbageCollectorMXBeans())
            result += Math.max(0L, gc.getCollectionCount());
        return result;
    }

    public static void main(String[] args) throws Exception {
        long before = count();
        Entry[] ring = new Entry[LANES];
        int identity = System.identityHashCode(monitor);
        synchronized (monitor) {
            for (int i = 0; i < 65536; i++) {
                int slot = i % LANES;
                if (i >= LANES) ring[slot].verify(i - LANES);
                ring[slot] = new Entry(i).copy();
                if ((i & 63) == 0) {
                    byte[] big = new byte[16384];
                    big[8192] = (byte) i;
                    escape = big;
                    if (!Thread.holdsLock(monitor) || System.identityHashCode(monitor) != identity)
                        throw new AssertionError("Monitor or identity changed");
                }
            }
            for (int i = 65536 - LANES; i < 65536; ++i) ring[i % LANES].verify(i);
        }
        long collections = count() - before;
        if (collections < 4) throw new AssertionError("No sustained automatic collections");
        System.out.println("PASS automatic GC collections=" + collections);
    }
}
