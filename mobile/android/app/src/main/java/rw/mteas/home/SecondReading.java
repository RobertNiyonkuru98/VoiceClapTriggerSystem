package rw.mteas.home;

import java.util.Arrays;
import java.util.List;

/** Whether a recording is worth reading a second time with the short word list. */
final class SecondReading {

    private SecondReading() {}

    /**
     * Never for a recording without words. With `onlyWith`, only if one of them is a whole word of
     * `text`. With `unlessWith`, not if `text` already holds one of them (claps.js classify).
     */
    static boolean needed(String text, List<String> onlyWith, List<String> unlessWith) {
        if (text.isEmpty()) return false;
        String heard = text.toLowerCase();
        for (String word : unlessWith) {
            if (heard.contains(word)) return false;
        }
        if (onlyWith.isEmpty()) return true;
        List<String> words = Arrays.asList(heard.split("\\s+"));
        for (String word : onlyWith) {
            if (words.contains(word)) return true;
        }
        return false;
    }
}
