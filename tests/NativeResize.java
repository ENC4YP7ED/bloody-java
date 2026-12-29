import java.lang.reflect.Field;
import java.lang.reflect.Method;

// The same class exercises the low-level native path on releases 8 through 25.
public final class NativeResize {
    public static void main(String[] args) throws Exception {
        Class<?> type = Class.forName("sun.misc.Unsafe");
        Field instance = type.getDeclaredField("theUnsafe");
        instance.setAccessible(true);
        Object unsafe = instance.get(null);
        Method allocate = type.getMethod("allocateMemory", long.class);
        Method resize = type.getMethod("reallocateMemory", long.class, long.class);
        Method release = type.getMethod("freeMemory", long.class);
        Method write = type.getMethod("putLong", long.class, long.class);
        Method read = type.getMethod("getLong", long.class);
        int loops = Integer.parseInt(args[0]);
        long bytes = 1024L * 1024L;
        for (int i = 0; i < loops; ++i) {
            long p = (long) allocate.invoke(unsafe, bytes);
            if (p == 0) throw new AssertionError("null native allocation");
            try {
                long first = 0x017dd44aa56L + i;
                long last = ~first;
                write.invoke(unsafe, p, first);
                write.invoke(unsafe, p + bytes - 8, last);
                p = (long) resize.invoke(unsafe, p, 2 * bytes);
                if (p == 0 || (long) read.invoke(unsafe, p) != first ||
                    (long) read.invoke(unsafe, p + bytes - 8) != last)
                    throw new AssertionError("bad resize");
                write.invoke(unsafe, p + 2 * bytes - 8, first);
                p = (long) resize.invoke(unsafe, p, 128L);
                if (p == 0 || (long) read.invoke(unsafe, p) != first)
                    throw new AssertionError("bad shrink");
            } finally {
                release.invoke(unsafe, p);
            }
        }
        System.out.println("PASS resize");
    }
}
