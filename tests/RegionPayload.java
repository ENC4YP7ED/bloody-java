import java.util.function.IntUnaryOperator;

/** Each isolated loader gives this method a distinct class and compiled body. */
public final class RegionPayload implements IntUnaryOperator {
    public int applyAsInt(int input) {
        return Integer.rotateLeft(input * 37 + 19, 7) ^ 0x13579bdf;
    }
}
