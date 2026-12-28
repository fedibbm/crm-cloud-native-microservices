package tn.crm.deal;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.math.BigDecimal;

import org.junit.jupiter.api.Test;

/** Une affaire close (gagnée ou perdue) ne bouge plus. */
class DealTest {

    @Test
    void uneAffaireGagneeEstDateeEtNeBougePlus() {
        Deal d = new Deal(1L, "Équipement réseau du siège", new BigDecimal("18500"));
        d.moveTo(Stage.QUALIFIED);
        d.moveTo(Stage.WON);
        assertThat(d.getClosedAt()).isNotNull();
        assertThatThrownBy(() -> d.moveTo(Stage.LOST)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void lesEtapesFinalesSontGagneeEtPerdue() {
        assertThat(Stage.WON.isFinal()).isTrue();
        assertThat(Stage.LOST.isFinal()).isTrue();
        assertThat(Stage.NEGOTIATION.isFinal()).isFalse();
    }
}
