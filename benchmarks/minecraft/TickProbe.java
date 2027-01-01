import com.sun.management.HotSpotDiagnosticMXBean;
import java.io.*;
import java.lang.management.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import javax.management.*;

/** Poll the platform MBeans in this VM. No bytecode changes or remote JMX listener. */
public final class TickProbe {
    private static long rss(String line) {
        return Long.parseLong(line.split("\\s+")[1]);
    }

    private static void collect() throws Exception {
        MBeanServer server = ManagementFactory.getPlatformMBeanServer();
        ObjectName mc = new ObjectName("net.minecraft.server:type=Server");
        com.sun.management.OperatingSystemMXBean os =
            (com.sun.management.OperatingSystemMXBean) ManagementFactory.getOperatingSystemMXBean();
        HotSpotDiagnosticMXBean vm = ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class);
        List<GarbageCollectorMXBean> collectors = ManagementFactory.getGarbageCollectorMXBeans();
        List<String> names = new ArrayList<>();
        for (GarbageCollectorMXBean gc : collectors) names.add(gc.getName());
        try (PrintWriter out = new PrintWriter(new OutputStreamWriter(
                new FileOutputStream("probe.tsv"), StandardCharsets.UTF_8), true)) {
            out.println("VM\t" + System.getProperty("java.runtime.version") + "\t" +
                System.getProperty("java.vm.vendor") + "\t" + String.join(",", names) +
                "\t" + vm.getVMOption("UseTLAB").getValue() + "\t" + os.getAvailableProcessors() +
                "\t" + vm.getVMOption("UseSerialGC").getValue() +
                "\t" + vm.getVMOption("MaxHeapSize").getValue());
            boolean registered = false;
            while (true) {
                long time = System.nanoTime();
                long count = 0, millis = 0;
                for (GarbageCollectorMXBean gc : collectors) {
                    count += Math.max(0, gc.getCollectionCount());
                    millis += Math.max(0, gc.getCollectionTime());
                }
                long current = 0, peak = 0;
                for (String line : Files.readAllLines(Paths.get("/proc/self/status"), StandardCharsets.US_ASCII)) {
                    if (line.startsWith("VmRSS:")) current = rss(line);
                    if (line.startsWith("VmHWM:")) peak = rss(line);
                }
                long[] ring = null;
                if (server.isRegistered(mc)) {
                    if (!registered) {
                        for (MBeanAttributeInfo a : server.getMBeanInfo(mc).getAttributes())
                            out.println("ATTR\t" + a.getName() + "\t" + a.getType());
                        registered = true;
                    }
                    Object value = server.getAttribute(mc, "tickTimes");
                    if (!(value instanceof long[])) throw new IOException("Unexpected tickTimes type");
                    ring = ((long[]) value).clone();
                }
                StringBuilder row = new StringBuilder(1600);
                row.append(time).append('\t').append(os.getProcessCpuTime()).append('\t')
                    .append(count).append('\t').append(millis).append('\t')
                    .append(current).append('\t').append(peak).append('\t')
                    .append(ManagementFactory.getMemoryMXBean().getHeapMemoryUsage().getUsed());
                if (ring != null) for (long tick : ring) row.append('\t').append(tick);
                out.println(row);
                if (out.checkError()) throw new IOException("Cannot write probe.tsv");
                Thread.sleep(250);
            }
        }
    }

    public static void premain(String args) {
        Thread thread = new Thread(() -> {
            try {
                collect();
            } catch (Exception ex) {
                System.err.println("TickProbe failed: " + ex);
                ex.printStackTrace();
            }
        }, "TickProbe");
        thread.setDaemon(true);
        thread.start();
    }
}
