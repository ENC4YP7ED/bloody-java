import java.io.RandomAccessFile;
import java.lang.management.BufferPoolMXBean;
import java.lang.management.ManagementFactory;
import java.nio.ByteBuffer;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;

public final class MappedFile {
    private static final int LENGTH = 2 * 1024 * 1024;
    private static final int PAGE = 4096;
    private static volatile ByteBuffer[] views;

    private static BufferPoolMXBean pool(String name) {
        for (BufferPoolMXBean p : ManagementFactory.getPlatformMXBeans(BufferPoolMXBean.class))
            if (name.equals(p.getName())) return p;
        throw new AssertionError("Missing buffer pool " + name);
    }

    // No original buffer or open file survives this frame. Only derived views
    // keep the mapping and native allocation alive during the next collection.
    private static void createViews(Path path) throws Exception {
        try (RandomAccessFile file = new RandomAccessFile(path.toFile(), "rw")) {
            file.setLength(LENGTH);
            MappedByteBuffer data = file.getChannel().map(FileChannel.MapMode.READ_WRITE, 0, LENGTH);
            ByteBuffer direct = ByteBuffer.allocateDirect(LENGTH);
            for (int i = 0; i < LENGTH; i += PAGE) {
                data.putInt(i, i ^ 0x4ab9c22e);
                direct.putInt(i, ~i);
            }
            data.force();
            for (int i = 0; i < LENGTH; i += PAGE) {
                file.seek(i);
                if (file.readInt() != (i ^ 0x4ab9c22e)) throw new AssertionError("map " + i);
            }
            data.position(PAGE);
            direct.position(PAGE);
            views = new ByteBuffer[] {data.slice().asReadOnlyBuffer(), direct.duplicate().slice()};
        }
    }

    private static void verifyViews() {
        System.gc();
        ByteBuffer[] pair = views;
        for (int i = PAGE; i < LENGTH; i += PAGE) {
            if (pair[0].getInt(i - PAGE) != (i ^ 0x4ab9c22e) || pair[1].getInt(i - PAGE) != ~i)
                throw new AssertionError("Lost backing store at " + i);
        }
        views = null;
    }

    public static void main(String[] args) throws Exception {
        Path path = Files.createTempFile(new java.io.File(".").toPath(), "bloody-map-", ".bin");
        try {
            BufferPoolMXBean mapped = pool("mapped"), direct = pool("direct");
            long mapBase = mapped.getTotalCapacity(), directBase = direct.getTotalCapacity();
            createViews(path);
            if (mapped.getTotalCapacity() < mapBase + LENGTH || direct.getTotalCapacity() < directBase + LENGTH)
                throw new AssertionError("Missing buffer capacity");
            verifyViews();
            // Cleaners can run asynchronously. Bound the wait and recheck both
            // pools, independently of whether a subsequent allocation succeeds.
            for (int attempt = 0; attempt < 100; ++attempt) {
                if (mapped.getTotalCapacity() <= mapBase && direct.getTotalCapacity() <= directBase) {
                    System.out.println("PASS mapped file and direct slices released");
                    return;
                }
                if (attempt % 10 == 0) System.gc();
                Thread.sleep(25);
            }
            throw new AssertionError("Retained capacity mapped=" + (mapped.getTotalCapacity() - mapBase)
                                     + " direct=" + (direct.getTotalCapacity() - directBase));
        } finally {
            Files.deleteIfExists(path);
        }
    }
}
