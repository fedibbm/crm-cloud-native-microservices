package tn.crm.deal;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.net.InetSocketAddress;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

/**
 * Régression de la version 1.0.0 : quand customer-service ne répondait pas, l'affaire était refusée avec
 * « Le client n'existe pas ». Un faux customer-service renvoie ici 200, 404 ou 503.
 */
class CustomerClientTest {

    private HttpServer server;

    private CustomerClient clientRepondant(int status) throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/customers/", ex -> { ex.sendResponseHeaders(status, -1); ex.close(); });
        server.start();
        return new CustomerClient("http://127.0.0.1:" + server.getAddress().getPort());
    }

    @AfterEach
    void stop() { if (server != null) server.stop(0); }

    @Test
    void clientExistant() throws Exception {
        assertThat(clientRepondant(200).exists(5L)).isTrue();
    }

    @Test
    void clientInexistant() throws Exception {
        assertThat(clientRepondant(404).exists(99L)).isFalse();
    }

    @Test
    void serviceEnPanneNEstPasUnClientInexistant() throws Exception {
        CustomerClient c = clientRepondant(503);
        assertThatThrownBy(() -> c.exists(5L)).isInstanceOf(CustomerServiceUnavailableException.class);
    }

    @Test
    void serviceInjoignable() {
        CustomerClient c = new CustomerClient("http://127.0.0.1:9");   // aucun service sur ce port
        assertThatThrownBy(() -> c.exists(5L)).isInstanceOf(CustomerServiceUnavailableException.class);
    }
}
