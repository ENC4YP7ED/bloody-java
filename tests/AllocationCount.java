// Run twice with identical VM flags and heap size. The only difference is
// how many escaping objects are created below. A TLAB or inline bypass would
// cause the allocator's allocation delta to miss these objects.
public final class AllocationCount {
    private static volatile Object[] escaped;
    private static final class Cell {
        final int value;
        Cell(int value) { this.value = value; }
    }

    public static void main(String[] args) {
        final int count = Integer.parseInt(args[0]);
        Object[] live = new Object[count * 2];
        for (int i = 0; i < count; ++i) {
            live[i * 2] = new Cell(i);
            live[i * 2 + 1] = new byte[32];
        }
        escaped = live;
        for (int i = 0; i < count; ++i) {
            if (((Cell) escaped[i * 2]).value != i || ((byte[]) escaped[i * 2 + 1])[17] != 0)
                throw new AssertionError("Corrupt or uncleared allocation " + i);
        }
        System.out.println("PASS count");
    }
}
