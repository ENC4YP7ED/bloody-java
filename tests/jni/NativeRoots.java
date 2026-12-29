import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.lang.management.ManagementFactory;
import java.lang.management.ClassLoadingMXBean;
import java.lang.ref.WeakReference;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicReference;

public final class NativeRoots extends ClassLoader {
    private static volatile Object pressure;

    private static native void hold(byte[] bytes);
    private static native byte[] take();
    private static native boolean weakIsClear();
    private static native long critical(int[] values);
    private static native int arrays(int count);

    private NativeRoots() { super(null); }

    private static WeakReference<byte[]> register() {
        byte[] source = new byte[65536];
        source[54321] = 71;
        hold(source);
        return new WeakReference<>(source);
    }

    private static void release(WeakReference<byte[]> ref) {
        byte[] result = take();
        if (result == null || result != ref.get() || result[54321] != 71)
            throw new AssertionError("Lost native root");
    }

    private static void loadCopies(int count) throws Exception {
        byte[] scratch = new byte[4096];
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (InputStream input = NativeRoots.class.getResourceAsStream("/Unloadable.class")) {
            int read;
            while ((read = input.read(scratch)) >= 0) bytes.write(scratch, 0, read);
        }
        byte[] image = bytes.toByteArray();
        for (int i = 0; i < count; ++i) {
            NativeRoots loader = new NativeRoots();
            Class<?> type = loader.defineClass("Unloadable", image, 0, image.length);
            if (type.getClassLoader() != loader) throw new AssertionError("Wrong class loader");
        }
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        WeakReference<byte[]> ref = register();
        System.gc();
        if (arrays(65536) != 65536) throw new AssertionError("JNI array allocation failed");
        AtomicReference<Throwable> failed = new AtomicReference<>();
        CountDownLatch start = new CountDownLatch(1);
        Thread churn = new Thread(() -> {
            try {
                start.await();
                for (int i = 0; i < 2048; ++i) pressure = new byte[65536];
            } catch (Throwable t) {
                failed.set(t);
            }
        });
        churn.start();
        int[] values = new int[16384];
        for (int i = 0; i < values.length; ++i) values[i] = i;
        long expected = (long) values.length * (values.length - 1) / 2;
        start.countDown();
        for (int i = 0; i < 1024; ++i) {
            if (critical(values) != expected + (long) i * values.length)
                throw new AssertionError("Pinned array did not survive collection");
        }
        churn.join();
        if (failed.get() != null) throw new AssertionError("Allocation worker", failed.get());
        if (values[8192] != 8192 + 1024) throw new AssertionError("Lost critical writes");
        release(ref);
        ClassLoadingMXBean metrics = ManagementFactory.getClassLoadingMXBean();
        long before = metrics.getUnloadedClassCount();
        loadCopies(96);
        for (int i = 0; i < 5; ++i) System.gc();
        if (ref.get() != null || !weakIsClear()) throw new AssertionError("Weak root retained");
        long unloaded = metrics.getUnloadedClassCount() - before;
        if (unloaded < 96) throw new AssertionError("Only " + unloaded + " classes unloaded");
        System.out.println("PASS JNI roots, 65536 JNI arrays, 1024 critical regions, unloaded=" + unloaded);
    }
}

final class Unloadable {}
