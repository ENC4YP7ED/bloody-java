import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.function.IntUnaryOperator;

/** Keep classes live so growth is visible independently of class unloading. */
public final class RegionProbe extends ClassLoader {
    private static volatile Object[] roots;
    private static byte[] image;

    private RegionProbe() { super(null); }

    private Class<?> copy() {
        return defineClass("RegionPayload", image, 0, image.length);
    }

    private static void exhaust() {
        roots = new Object[32768];
        for (int i = 0; i < roots.length; i++) roots[i] = new RegionProbe().copy();
        throw new AssertionError("Metaspace bound was not reached");
    }

    private static void recover() throws Exception {
        try {
            exhaust();
        } catch (OutOfMemoryError full) {
            roots = null;
            String message = full.getMessage();
            if (message == null || !(message.contains("Metaspace") || message.contains("class space")))
                throw full;
            for (int i = 0; i < 3; i++) System.gc();
            IntUnaryOperator instance = (IntUnaryOperator) new RegionProbe().copy().getDeclaredConstructor().newInstance();
            if (instance.applyAsInt(0) != (Integer.rotateLeft(19, 7) ^ 0x13579bdf))
                throw new AssertionError("Recovery failed");
            System.out.println("PASS metaspace recovery");
            return;
        }
        throw new AssertionError("Missing metadata exhaustion");
    }

    public static void main(String[] args) throws Exception {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        try (InputStream source = RegionProbe.class.getResourceAsStream("/RegionPayload.class")) {
            byte[] chunk = new byte[4096];
            int n;
            while ((n = source.read(chunk)) >= 0) buffer.write(chunk, 0, n);
        }
        image = buffer.toByteArray();
        if (args[0].equals("exhaust")) {
            recover();
            return;
        }
        int count = Integer.parseInt(args[0]);
        roots = new Object[count];
        for (int i = 0; i < count; ++i) {
            Class<?> type = new RegionProbe().copy();
            IntUnaryOperator f = (IntUnaryOperator) type.getDeclaredConstructor().newInstance();
            roots[i] = f;
            int value = i;
            int expected = i;
            for (int j = 0; j < 4096; ++j) {
                value = f.applyAsInt(value);
                expected = Integer.rotateLeft(expected * 37 + 19, 7) ^ 0x13579bdf;
            }
            if (value != expected) throw new AssertionError("Bad compiled result");
        }
        System.out.println("PASS regions " + count);
    }
}
