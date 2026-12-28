package tn.crm.invoice;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.math.BigDecimal;
import java.time.LocalDate;

import org.junit.jupiter.api.Test;

/** Règles de facturation : TVA à 19 %, montants à trois décimales, échéance à 30 jours, paiement unique. */
class InvoiceTest {

    @Test
    void calculeLaTvaEtLeTtcAuMillime() {
        Invoice inv = new Invoice("FAC-2026-0001", 1L, 5L, "Câblage réseau", new BigDecimal("18500"));
        assertThat(inv.getVat()).isEqualByComparingTo("3515.000");
        assertThat(inv.getAmountInclTax()).isEqualByComparingTo("22015.000");
        assertThat(inv.getAmountInclTax().scale()).isEqualTo(3);
    }

    @Test
    void arrondiAuMillimeLePlusProche() {
        Invoice inv = new Invoice("FAC-2026-0002", 2L, 5L, "Licence", new BigDecimal("0.0105"));
        assertThat(inv.getVat()).isEqualByComparingTo("0.002");
    }

    @Test
    void echeanceATrenteJours() {
        Invoice inv = new Invoice("FAC-2026-0003", 3L, 5L, "Audit", new BigDecimal("1000"));
        assertThat(inv.getDueDate()).isEqualTo(LocalDate.now().plusDays(30));
    }

    @Test
    void uneFactureNeSeRegleQuUneFois() {
        Invoice inv = new Invoice("FAC-2026-0004", 4L, 5L, "Formation", new BigDecimal("1000"));
        inv.markPaid();
        assertThatThrownBy(inv::markPaid).isInstanceOf(IllegalArgumentException.class);
    }
}
