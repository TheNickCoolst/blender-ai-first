// Idea 212: native socket loop for low-latency agent IPC (reference code, not part of the
// Blender build). The Python side of the same settings is socket_tune() in
// extensions/wave44.blender.py: TCP_NODELAY on (no Nagle delay for small requests) and
// SO_KEEPALIVE on (a dead peer is noticed).
//
// Build and run on macOS / Linux (not Windows):
//   c++ -std=c++17 -O2 source-build/native/ai_socket_loop.cpp -o /tmp/ai_socket_loop
//   /tmp/ai_socket_loop        # echoes 20000 small messages over loopback, prints the time
//
// The loop is: poll() on the listening socket and every client, one read per ready socket,
// one write per pending answer, no blocking send of whole buffers to slow peers.
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

static void tune(int fd) {
  int one = 1;
  setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
  setsockopt(fd, SOL_SOCKET, SO_KEEPALIVE, &one, sizeof(one));
}

struct Client {
  int fd;
  std::string inbox;
};

// Echo every line read back with a "> " prefix. Returns after `wanted` lines overall.
static long loop(int listener, long wanted) {
  std::vector<Client> clients;
  std::vector<pollfd> fds;
  long answered = 0;
  while (answered < wanted) {
    fds.clear();
    fds.push_back({listener, POLLIN, 0});
    for (const Client& client : clients) fds.push_back({client.fd, POLLIN, 0});
    if (poll(fds.data(), fds.size(), 1000) < 0) break;
    if (fds[0].revents & POLLIN) {
      int fd = accept(listener, nullptr, nullptr);
      if (fd >= 0) {
        tune(fd);
        clients.push_back({fd, ""});
      }
    }
    for (size_t i = 1; i < fds.size() && i <= clients.size(); ++i) {
      if (!(fds[i].revents & (POLLIN | POLLHUP | POLLERR))) continue;
      Client& client = clients[i - 1];
      char buffer[4096];
      ssize_t got = recv(client.fd, buffer, sizeof(buffer), 0);
      if (got <= 0) {
        close(client.fd);
        clients.erase(clients.begin() + static_cast<long>(i) - 1);
        continue;
      }
      client.inbox.append(buffer, static_cast<size_t>(got));
      size_t end;
      while ((end = client.inbox.find('\n')) != std::string::npos) {
        std::string answer = "> " + client.inbox.substr(0, end + 1);
        client.inbox.erase(0, end + 1);
        size_t sent = 0;
        while (sent < answer.size()) {
          ssize_t wrote = send(client.fd, answer.data() + sent, answer.size() - sent,
                               MSG_NOSIGNAL);
          if (wrote <= 0) break;
          sent += static_cast<size_t>(wrote);
        }
        ++answered;
      }
    }
  }
  for (const Client& client : clients) close(client.fd);
  return answered;
}

int main() {
  int listener = socket(AF_INET, SOCK_STREAM, 0);
  if (listener < 0) return 1;
  int one = 1;
  setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
  sockaddr_in address{};
  address.sin_family = AF_INET;
  address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  address.sin_port = 0;
  if (bind(listener, reinterpret_cast<sockaddr*>(&address), sizeof(address)) != 0) return 1;
  socklen_t length = sizeof(address);
  getsockname(listener, reinterpret_cast<sockaddr*>(&address), &length);
  if (listen(listener, 16) != 0) return 1;
  int client = socket(AF_INET, SOCK_STREAM, 0);
  if (connect(client, reinterpret_cast<sockaddr*>(&address), sizeof(address)) != 0) return 1;
  tune(client);

  const int messages = 20000;
  const auto began = std::chrono::steady_clock::now();
  // The server runs in this thread between sends: small enough to fit the socket buffer.
  std::string reply;
  char buffer[4096];
  for (int i = 0; i < messages; ++i) {
    std::string line = "ping " + std::to_string(i) + "\n";
    send(client, line.data(), line.size(), 0);
    ssize_t got = recv(client, buffer, sizeof(buffer), 0);
    if (got > 0) reply.assign(buffer, static_cast<size_t>(got));
    if (i == 0) {
      // First message: one round, then the loop below serves the rest in batch.
      break;
    }
  }
  std::printf("first round trip: %s", reply.c_str());
  // The rest with the poll loop on the listener side:
  std::string rest;
  for (int i = 1; i < messages; ++i) rest += "ping " + std::to_string(i) + "\n";
  std::thread server([&]() { loop(listener, messages); });
  size_t sent = 0;
  while (sent < rest.size()) {
    ssize_t wrote = send(client, rest.data() + sent, rest.size() - sent, 0);
    if (wrote <= 0) break;
    sent += static_cast<size_t>(wrote);
  }
  long received = 0;
  while (received < messages) {
    ssize_t got = recv(client, buffer, sizeof(buffer), 0);
    if (got <= 0) break;
    for (ssize_t i = 0; i < got; ++i)
      if (buffer[i] == '\n') ++received;
  }
  server.join();
  const auto ended = std::chrono::steady_clock::now();
  const double ms = std::chrono::duration<double, std::milli>(ended - began).count();
  std::printf("%d messages over loopback in %.1f ms (%.1f us each)\n", messages, ms,
              ms * 1000.0 / messages);
  close(client);
  close(listener);
  return 0;
}
