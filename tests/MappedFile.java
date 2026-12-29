import java.io.RandomAccessFile;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;

public final class MappedFile {
    public static void main(String[] args) throws Exception {
        Path path = Files.createTempFile(new java.io.File(".").toPath(), "bloody-map-", ".bin");
        try (RandomAccessFile file = new RandomAccessFile(path.toFile(), "rw")) {
            int length = 2097152;
            file.setLength(length);
            MappedByteBuffer data = file.getChannel().map(FileChannel.MapMode.READ_WRITE, 0, length);
            for (int i = 0; i < length; i += 4096) data.putInt(i, i ^ 0x4ab9c22e);
            data.force();
            for (int i = 0; i < length; i += 4096) {
                file.seek(i);
                if (file.readInt() != (i ^ 0x4ab9c22e)) throw new AssertionError("map " + i);
            }
        } finally {
            Files.deleteIfExists(path);
        }
        System.gc();
        System.out.println("PASS mapped file");
    }
}
