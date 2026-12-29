import java.nio.ByteBuffer;
import java.lang.ref.SoftReference;
import java.util.ArrayList;
import java.util.List;

public final class Exhaustion {
    private static volatile Object keep;
    private static SoftReference<byte[]> cache;
    private static void populateCache() {
        cache = new SoftReference<>(new byte[4 * 1024 * 1024]);
    }
    private static void fill(boolean direct) {
        List<Object> live = new ArrayList<Object>();
        keep = live;
        for (int i = 0; i < 512; i++) {
            live.add(direct ? ByteBuffer.allocateDirect(1024 * 1024) : new byte[1024 * 1024]);
        }
        throw new AssertionError("memory limit ignored");
    }

    public static void main(String[] args) {
        boolean direct = args[0].equals("direct");
        if (!direct) populateCache();
        try {
            fill(direct);
        } catch (OutOfMemoryError expected) {
            keep = null;
            if (!direct && cache.get() != null)
                throw new AssertionError("Heap exhaustion left the soft cache live");
            System.gc();
            if (direct) {
                ByteBuffer b = ByteBuffer.allocateDirect(1024 * 1024);
                b.putLong(0, 0x1234L);
                if (b.getLong(0) != 0x1234L) throw new AssertionError("native recovery");
                keep = b;
            } else {
                byte[] b = new byte[1024 * 1024];
                if (b[42] != 0) throw new AssertionError("heap recovery");
                keep = b;
            }
            System.out.println("PASS recovery " + args[0]);
            return;
        }
        throw new AssertionError("missing OutOfMemoryError");
    }
}
