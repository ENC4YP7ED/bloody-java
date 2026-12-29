import java.nio.ByteBuffer;
import java.lang.management.GarbageCollectorMXBean;
import java.lang.management.ManagementFactory;

/** One Java 8 class file exercises all five JDKs without a custom allocation API. */
public final class MemoryTour {
    private static volatile byte[][] live;

    public static void main(String[] args) {
        if (args.length > 0) {
            System.out.println("argument=" + args[0]);
            if (args.length > 1) System.exit(Integer.parseInt(args[1]));
        }
        live = new byte[512][];
        ByteBuffer data = ByteBuffer.allocateDirect(4096);
        for (int i = 0; i < 65536; i++) {
            byte[] page = new byte[1024];
            page[0] = (byte) i;
            live[i % live.length] = page;
            data.putInt((i % 1024) * 4, i);
        }
        System.gc();
        long sum = 0;
        for (int i = 0; i < live.length; i++) {
            if ((live[i][0] & 255) != (i & 255)) throw new AssertionError("array");
            sum += live[i][0] & 255;
        }
        for (int i = 0; i < 1024; i++) {
            int value = data.getInt(i * 4);
            if (value != 64512 + i) throw new AssertionError("direct buffer");
            sum += value;
        }
        long collections = 0;
        for (GarbageCollectorMXBean collector : ManagementFactory.getGarbageCollectorMXBeans())
            collections += Math.max(collector.getCollectionCount(), 0);
        System.out.println("Java " + System.getProperty("java.version") + "    " + collections +
                           " collections    checksum " + sum);
    }
}
