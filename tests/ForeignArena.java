import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.ValueLayout;

public final class ForeignArena {
    public static void main(String[] args) {
        for (int i = 0; i < 16; ++i) {
            MemorySegment view;
            try (Arena arena = Arena.ofConfined()) {
                MemorySegment segment = arena.allocate(1024 * 1024, 4096);
                if (segment.address() % 4096 != 0) throw new AssertionError("alignment");
                view = segment.asSlice(8192, 128);
                if (view.get(ValueLayout.JAVA_LONG, 8) != 0) throw new AssertionError("dirty bytes");
                view.set(ValueLayout.JAVA_LONG, 8, i + 123L);
                if (segment.get(ValueLayout.JAVA_LONG, 8200) != i + 123L)
                    throw new AssertionError("alias");
            }
            try {
                view.get(ValueLayout.JAVA_LONG, 8);
                throw new AssertionError("closed view still readable");
            } catch (IllegalStateException expected) {
                // Storage lifetime belongs to the enclosing arena.
            }
        }
        System.out.println("PASS foreign arena");
    }
}
