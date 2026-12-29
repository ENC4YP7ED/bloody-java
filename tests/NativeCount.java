import java.nio.ByteBuffer;

// Force native payloads to remain live. A replacement using heap arrays or
// a collector-only integration cannot produce the matching native byte delta.
public final class NativeCount {
    private static volatile ByteBuffer[] keep;
    public static void main(String[] args) {
        int count = Integer.parseInt(args[0]);
        ByteBuffer[] blocks = new ByteBuffer[count];
        for (int i = 0; i < count; ++i) {
            ByteBuffer block = ByteBuffer.allocateDirect(32768);
            if (!block.isDirect() || block.getLong(32760) != 0) throw new AssertionError();
            block.putLong(32760, i);
            blocks[i] = block;
        }
        keep = blocks;
        for (int i = 0; i < count; ++i)
            if (blocks[i].getLong(32760) != i) throw new AssertionError();
        System.out.println("PASS direct");
    }
}
