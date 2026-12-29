import com.sun.management.HotSpotDiagnosticMXBean;
import java.lang.management.ManagementFactory;

/** Exercise a 64-bit reservation with a small live set in both pointer modes. */
public final class HeapRange {
    public static void main(String[] args) {
        HotSpotDiagnosticMXBean vm = ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class);
        String compressed = vm.getVMOption("UseCompressedOops").getValue();
        if (!args[0].equals(compressed)) throw new AssertionError("Wrong pointer mode " + compressed);
        Runtime rt = Runtime.getRuntime();
        long max = rt.maxMemory();
        long start = rt.totalMemory();
        if (max < 5L * 1024 * 1024 * 1024 || start > 100L * 1024 * 1024)
            throw new AssertionError("Unexpected sizes " + max + "/" + start);
        MemoryTour.main(new String[0]);
        long end = rt.totalMemory();
        if (end > 128L * 1024 * 1024) throw new AssertionError("Unexpected commitment " + end);
        System.out.printf("PASS max=%d start=%d end=%d%n", max, start, end);
    }
}
