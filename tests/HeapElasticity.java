/** Check actual committed memory at both ends of a live-set spike. */
public final class HeapElasticity {
    private static volatile byte[][] live;
    private static final long MIB = 1024L * 1024L;

    private static long fill() {
        live = new byte[1024][];
        for (int i = 0; i < live.length; i++) {
            byte[] block = new byte[64 * 1024];
            block[17] = (byte) i;
            block[block.length - 1] = (byte) ~i;
            live[i] = block;
        }
        System.gc();
        for (int i = 0; i < live.length; i++) {
            byte[] block = live[i];
            if (block[17] != (byte) i || block[block.length - 1] != (byte) ~i)
                throw new AssertionError("Corruption during expansion");
        }
        return Runtime.getRuntime().totalMemory();
    }

    public static void main(String[] args) {
        long initial = Runtime.getRuntime().totalMemory();
        long peak = fill();
        live = null;
        // The default shrink policy ramps through several full collections.
        for (int i = 0; i < 8; ++i) System.gc();
        long end = Runtime.getRuntime().totalMemory();
        String sizes = "initial=" + initial + " peak=" + peak + " end=" + end;
        if (peak < 64 * MIB || peak < initial + 32 * MIB || end > peak - 16 * MIB)
            throw new AssertionError(sizes);
        System.out.println("PASS resize heap " + sizes);
    }
}
