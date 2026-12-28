package tn.crm.deal;

/** Étapes du pipeline commercial, dans l'ordre. WON et LOST sont finales. */
public enum Stage {
    NEW, QUALIFIED, PROPOSAL, NEGOTIATION, WON, LOST;

    public boolean isFinal() {
        return this == WON || this == LOST;
    }
}
