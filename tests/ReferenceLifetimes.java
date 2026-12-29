import java.lang.ref.PhantomReference;
import java.lang.ref.Reference;
import java.lang.ref.ReferenceQueue;
import java.lang.ref.WeakReference;

public final class ReferenceLifetimes {
    private static final ReferenceQueue<Object> queue = new ReferenceQueue<>();
    private static volatile Object root;
    private static WeakReference<Object> weak;
    private static PhantomReference<Object> phantom;

    private static void install() {
        Object object = new byte[131072];
        root = object;
        weak = new WeakReference<>(object, queue);
        phantom = new PhantomReference<>(object, queue);
        System.gc();
        if (weak.get() != root || queue.poll() != null) throw new AssertionError("Early enqueue");
    }

    public static void main(String[] args) throws Exception {
        install();
        root = null;
        boolean sawWeak = false;
        boolean sawPhantom = false;
        for (int pass = 0; pass < 12 && !(sawWeak && sawPhantom); ++pass) {
            System.gc();
            Reference<?> r = queue.remove(250);
            if (r == null) continue;
            if (r == weak && !sawWeak) sawWeak = true;
            else if (r == phantom && !sawPhantom) sawPhantom = true;
            else throw new AssertionError("Duplicate or unknown reference");
        }
        if (!sawWeak || !sawPhantom || weak.get() != null || phantom.get() != null)
            throw new AssertionError("Reference lifetime mismatch");
        phantom.clear();
        System.out.println("PASS reference queues");
    }
}
