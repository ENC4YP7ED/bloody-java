import java.lang.management.BufferPoolMXBean;
import java.lang.management.ManagementFactory;
import java.nio.ByteBuffer;

// Force native payloads to remain live. A replacement using heap arrays or
// a collector-only integration cannot produce the matching native byte delta.
public final class NativeCount {
    private static volatile ByteBuffer[] keep;

    private static BufferPoolMXBean directPool() {
        for (BufferPoolMXBean pool : ManagementFactory.getPlatformMXBeans(BufferPoolMXBean.class))
            if (pool.getName().equals("direct")) return pool;
        throw new AssertionError("Missing direct buffer pool");
    }

    public static void main(String[] args) {
        int count = Integer.parseInt(args[0]);
        int size = Integer.parseInt(args[1]);
        BufferPoolMXBean pool = directPool();
        ByteBuffer[] blocks = new ByteBuffer[count];
        long startCount = pool.getCount();
        long startCapacity = pool.getTotalCapacity();
        for (int i = 0; i < count; ++i) {
            ByteBuffer block = ByteBuffer.allocateDirect(size);
            if (!block.isDirect() || block.getLong(size - 8) != 0) throw new AssertionError();
            block.putLong(size - 8, i + 1L);
            blocks[i] = block;
        }
        keep = blocks;
        for (int i = 0; i < count; ++i)
            if (blocks[i].getLong(size - 8) != i + 1L) throw new AssertionError();
        long live = pool.getCount() - startCount;
        long capacity = pool.getTotalCapacity() - startCapacity;
        if (live != count || capacity != (long) count * size)
            throw new AssertionError("Unexpected direct buffer pool change " + live + "/" + capacity);
        System.out.println("PASS direct count=" + live + " capacity=" + capacity);
    }
}
