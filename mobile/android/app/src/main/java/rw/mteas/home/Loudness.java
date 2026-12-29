package rw.mteas.home;

/** block_energy from mteas/clap_detector.py: the average absolute amplitude of one block. */
final class Loudness {

    private Loudness() {}

    static double of(short[] block, int length) {
        if (length <= 0) return 0;
        long sum = 0;
        for (int i = 0; i < length; i++) sum += Math.abs((int) block[i]);
        return (double) sum / length;
    }
}
