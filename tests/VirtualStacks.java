import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicInteger;

// Compiled only on 21 and 25. A suspended continuation is a movable heap
// object. Its embedded stack references must survive relocation and resumption.
public final class VirtualStacks {
    private static void waitForGc(int id, CountDownLatch ready, CountDownLatch resume,
                                  AtomicInteger finished) {
        long[] live = new long[1024];
        live[512] = id;
        int identity = System.identityHashCode(live);
        ready.countDown();
        try { resume.await(); }
        catch (InterruptedException e) { throw new AssertionError(e); }
        if (live[512] == id && identity == System.identityHashCode(live))
            finished.incrementAndGet();
    }

    public static void main(String[] args) throws Exception {
        int n = 256;
        CountDownLatch ready = new CountDownLatch(n);
        CountDownLatch resume = new CountDownLatch(1);
        AtomicInteger finished = new AtomicInteger();
        List<Thread> threads = new ArrayList<>();
        for (int i = 0; i < n; ++i) {
            int id = i;
            threads.add(Thread.startVirtualThread(() -> waitForGc(id, ready, resume, finished)));
        }
        ready.await();
        for (int i = 0; i < 3; ++i) System.gc();
        resume.countDown();
        for (Thread t : threads) t.join();
        if (finished.get() != n) throw new AssertionError("lost continuation state");
        System.out.println("PASS virtual stacks " + n);
    }
}
