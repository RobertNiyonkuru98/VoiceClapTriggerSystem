package rw.mteas.home;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.Test;

public class SecondReadingTest {

    private static final List<String> NONE = Collections.emptyList();

    @Test
    public void runsOnlyWhenTheAnswerCanUseIt() {
        assertFalse(SecondReading.needed("", NONE, NONE));
        assertTrue(SecondReading.needed("please", NONE, NONE));
        List<String> hell = Arrays.asList("hell");
        assertFalse(SecondReading.needed("help me", hell, NONE));
        assertFalse(SecondReading.needed("hello there", hell, NONE));
        assertTrue(SecondReading.needed("help hell", hell, NONE));
        List<String> services = Arrays.asList("fire", "police");
        assertFalse(SecondReading.needed("the police", NONE, services));
        assertTrue(SecondReading.needed("please", NONE, services));
    }
}
