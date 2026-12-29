package rw.mteas.home;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

public class LoudnessTest {

    @Test
    public void averagesTheAbsoluteAmplitude() {
        assertEquals(0, Loudness.of(new short[4], 4), 0);
        assertEquals(1000, Loudness.of(new short[] {1000, -1000, 1000, -1000}, 4), 0);
        assertEquals(32768, Loudness.of(new short[] {Short.MIN_VALUE}, 1), 0);
        assertEquals(50, Loudness.of(new short[] {50, -50, 9999}, 2), 0);
        assertEquals(0, Loudness.of(new short[0], 0), 0);
    }
}
