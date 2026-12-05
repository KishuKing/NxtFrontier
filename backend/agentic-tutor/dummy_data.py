"""Dummy bulk study material, segregated topics, and initial quiz responses."""

# Shared bulk notes uploaded by the student (common context across all topic tutors)
bulk_study_notes = """
COMPUTER NETWORKING MASTER NOTES (BULK UPLOAD — MODULE 1 TO 3):

====================================================================
MODULE 1: TRANSPORT LAYER PROTOCOLS (TCP & UDP)
====================================================================
1. Overview of the Transport Layer (Layer 4):
   The Transport Layer provides end-to-end communication between application processes running on
   different hosts. It uses port numbers (0–65535) to multiplex and demultiplex data from multiple
   applications on the same host. The two primary transport protocols are TCP and UDP.

2. TCP Characteristics (Transmission Control Protocol):
   - Connection-oriented: A logical connection must be established before data is exchanged and
     properly torn down afterward (FIN / ACK).
   - Reliable & Ordered Delivery: Every byte is tracked using 32-bit sequence numbers and
     acknowledgment (ACK) numbers. Lost or corrupted segments are retransmitted automatically.
   - Error Detection: Uses a 16-bit header checksum covering the TCP header, payload, and a
     pseudo-header to detect bit errors during transmission.
   - Full-Duplex Byte Stream: Both sides can send and receive simultaneously without preserving
     application message boundaries.

3. TCP Three-Way Handshake (Connection Establishment):
   Before sending application data, client and server synchronize initial sequence numbers (ISN):
   - Step 1 (SYN): The client sends a segment with the SYN flag set and a random Initial Sequence
     Number (e.g., seq = x).
   - Step 2 (SYN-ACK): The server allocates buffers, sets both SYN and ACK flags, chooses its own
     ISN (seq = y), and sets ack = x + 1 to acknowledge the client's SYN.
   - Step 3 (ACK): The client replies with ACK set and ack = y + 1. Once received, the connection
     is in the ESTABLISHED state and data transfer begins.
   Why 3 steps instead of 2? Both sides must confirm that the other side can send AND receive,
   and both must agree on each other's starting sequence numbers to prevent old duplicate packets
   from corrupting a new connection.

4. TCP Flow Control (Sliding Window):
   - Purpose: Protects the RECEIVER from being overwhelmed by a fast sender when the receiver's
     application reads data slowly from its receive buffer.
   - Mechanism: TCP uses a dynamic Sliding Window. In every ACK segment, the receiver advertises
     its available buffer space in the Receive Window (rwnd) header field.
   - Sender Constraint: The sender ensures that (LastByteSent - LastByteAcked) <= rwnd.
   - Zero Window: If rwnd = 0, the sender pauses data transmission and periodically sends small
     window probe packets until buffer space frees up.

5. TCP Congestion Control:
   - Purpose: Protects the NETWORK (routers and intermediate links) from packet loss and router
     queue overflow—distinct from flow control, which protects only the receiver.
   - Congestion Window (cwnd): The sender maintains cwnd alongside rwnd and limits unacknowledged
     data in flight to min(cwnd, rwnd).
   - Key Phases:
     * Slow Start: cwnd starts small (e.g., 1–10 MSS) and doubles every Round-Trip Time (RTT)
       exponentially until it reaches the slow-start threshold (ssthresh) or packet loss occurs.
     * Congestion Avoidance: Beyond ssthresh, cwnd grows linearly (roughly +1 MSS per RTT).
     * Packet Loss Reaction: Triple duplicate ACKs trigger Fast Retransmit and Fast Recovery
       (halving cwnd); a Retransmission Timeout (RTO) indicates severe congestion and resets
       cwnd back to 1 MSS.

6. TCP vs UDP Comparison:
   - TCP: Connection-oriented, 20-byte minimum header, guaranteed delivery, ordered segments,
     flow control, congestion control, higher latency/overhead. Best for HTTP/HTTPS, SSH, FTP,
     SMTP (email), and file transfers where accuracy is mandatory.
   - UDP (User Datagram Protocol): Connectionless (no handshake), tiny 8-byte fixed header,
     no acknowledgments, no retransmissions, no ordering guarantee, minimal latency. Best for
     live video/audio streaming, VoIP, online multiplayer gaming, and DNS lookups where speed
     and low jitter matter more than recovering an occasional dropped packet.

====================================================================
MODULE 2: OSI MODEL & LAYERED ENCAPSULATION
====================================================================
7. The 7 Layers of the OSI Reference Model (Bottom to Top):
   - Layer 1 (Physical): Raw bit transmission over cables, fiber, or radio waves (voltages, pins).
   - Layer 2 (Data Link): Node-to-node framing on the local link using MAC addresses (Ethernet, Wi-Fi).
   - Layer 3 (Network): Logical addressing (IP) and packet routing across multiple networks.
   - Layer 4 (Transport): End-to-end process delivery, ports, segmentation, reliability (TCP/UDP).
   - Layer 5 (Session): Establishes, manages, and terminates application sessions/checkpoints.
   - Layer 6 (Presentation): Data translation, character encoding, compression, and encryption (TLS).
   - Layer 7 (Application): Network services directly used by user applications (HTTP, DNS, SMTP).

8. Encapsulation & Network Devices:
   - Data units by layer: Data (L5–L7) -> Segment (L4) -> Packet (L3) -> Frame (L2) -> Bits (L1).
   - Repeaters/Hubs operate at Layer 1; Switches/Bridges operate at Layer 2 using MAC tables;
     Routers operate at Layer 3 using IP routing tables.

====================================================================
MODULE 3: IP ADDRESSING & SUBNETTING
====================================================================
9. IPv4 Addressing & CIDR Subnetting:
   - An IPv4 address is 32 bits (4 octets, 0–255 each).
   - CIDR notation (/n) specifies n leading network bits and (32 - n) host bits.
   - Total addresses in a /n subnet = 2^(32 - n).
   - Usable host addresses = 2^(32 - n) - 2 (subtracting the all-zeros network ID and the
     all-ones broadcast address). Example: /24 has 2^8 - 2 = 254 usable hosts.
   - Private IPv4 Ranges (RFC 1918, require NAT to reach the internet):
     10.0.0.0/8, 172.16.0.0/12 (172.16.0.0–172.31.255.255), and 192.168.0.0/16.
"""

topic_knowledge = {
    "Three-Way Handshake": (
        "TCP establishes connections through three steps: SYN, SYN-ACK, and ACK. "
        "1) Client sends SYN with an initial sequence number (seq = x). "
        "2) Server replies with SYN-ACK (seq = y, ack = x + 1), confirming receipt and sharing its own ISN. "
        "3) Client sends ACK (ack = y + 1). Three steps are required so both sides confirm bidirectional "
        "reachability and synchronize initial sequence numbers before data flows."
    ),
    "Flow Control": (
        "TCP flow control prevents a fast sender from overflowing a slow receiver's buffer. "
        "It uses a sliding window mechanism where the receiver advertises its free buffer space "
        "in the Receive Window (rwnd) field of every ACK. The sender must keep unacknowledged bytes "
        "at or below rwnd; if rwnd drops to 0, the sender pauses and sends window probes."
    ),
    "Congestion Control": (
        "TCP congestion control prevents the sender from overloading intermediate network routers and links "
        "(unlike flow control, which protects the receiver). The sender maintains a congestion window (cwnd) "
        "and caps in-flight data at min(cwnd, rwnd). Slow Start doubles cwnd each RTT up to ssthresh, "
        "Congestion Avoidance grows cwnd linearly, and packet loss shrinks cwnd (halved on triple duplicate ACK, "
        "reset to 1 MSS on timeout)."
    ),
    "TCP vs UDP": (
        "TCP is connection-oriented (20-byte+ header) and guarantees reliable, ordered delivery via handshakes, "
        "ACKs, and retransmissions—ideal for web browsing (HTTPS), email, and file transfers. "
        "UDP is connectionless (8-byte header) with no delivery or ordering guarantees, giving minimal latency—ideal "
        "for live video streaming, VoIP, online gaming, and DNS queries."
    ),
    "TCP Characteristics": (
        "TCP provides a reliable, full-duplex, ordered byte-stream service using 32-bit sequence/ACK numbers, "
        "a 16-bit error-checking checksum, retransmissions on loss, flow control, and congestion control."
    ),
    "OSI Layers": (
        "The OSI model has 7 layers from bottom to top: 1-Physical (bits), 2-Data Link (frames/MAC), "
        "3-Network (packets/IP), 4-Transport (segments/ports), 5-Session (dialog control), "
        "6-Presentation (encoding/encryption), 7-Application (HTTP/DNS/SMTP)."
    ),
    "Network Devices by Layer": (
        "Hubs and repeaters work at Layer 1 (Physical). Switches and bridges work at Layer 2 "
        "(Data Link) by learning MAC addresses. Routers work at Layer 3 (Network) by forwarding IP packets "
        "between different networks."
    ),
    "Subnet Masks & CIDR": (
        "A subnet mask or CIDR prefix (/n) splits a 32-bit IPv4 address into n network bits and (32 - n) host bits. "
        "For /24 (255.255.255.0), there are 8 host bits, yielding 2^8 - 2 = 254 usable host addresses "
        "(excluding the network address and broadcast address)."
    ),
    "Private vs Public IP": (
        "Private IPv4 addresses (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) are reserved for internal LANs "
        "and are not routable on the public internet without Network Address Translation (NAT)."
    ),
}

topics = {
    "tcp_001": {
        "topic_id": "tcp_001",
        "topic_name": "TCP & Transport Layer",
        "summary": (
            "Covers TCP reliability characteristics, three-way handshake, sliding-window flow control, "
            "congestion control (cwnd/Slow Start), and TCP vs UDP trade-offs."
        ),
        "concepts": [
            "Three-Way Handshake",
            "Flow Control",
            "Congestion Control",
            "TCP vs UDP",
            "TCP Characteristics",
        ],
    },
    "osi_001": {
        "topic_id": "osi_001",
        "topic_name": "OSI Model & Layering",
        "summary": "Covers the 7 OSI layers, data encapsulation units, and where switches vs routers operate.",
        "concepts": [
            "OSI Layers",
            "Network Devices by Layer",
        ],
    },
    "ip_001": {
        "topic_id": "ip_001",
        "topic_name": "IP Addressing & Subnetting",
        "summary": "Covers IPv4 structure, subnet masks, CIDR host calculations, and private IP ranges.",
        "concepts": [
            "Subnet Masks & CIDR",
            "Private vs Public IP",
        ],
    },
}

# Realistic 10-question initial quiz for tcp_001: 5 incorrect answers, 5 correct answers.
# Concept breakdown:
# - Three-Way Handshake: 0/2 (0%)   -> Weakest, taught 1st
# - Flow Control:        1/2 (50%)  -> Weak, taught next
# - Congestion Control:  1/2 (50%)  -> Weak, taught next
# - TCP vs UDP:          1/2 (50%)  -> Weak, taught next
# - TCP Characteristics: 2/2 (100%) -> Mastered on initial quiz, skipped by tutor
quiz_results = {
    "student_id": "student_101",
    "topic_id": "tcp_001",
    "topic_name": "TCP & Transport Layer",
    "questions": [
        {
            "question": "What are the exact three flag steps exchanged during a TCP Three-Way Handshake?",
            "concept": "Three-Way Handshake",
            "student_answer": "SYN followed by ACK",
            "correct_answer": "SYN, SYN-ACK, and ACK",
            "is_correct": False,
        },
        {
            "question": "Why does TCP require a three-step handshake instead of two steps?",
            "concept": "Three-Way Handshake",
            "student_answer": "To encrypt the payload before sending it",
            "correct_answer": "To confirm bidirectional reachability and synchronize both sides' initial sequence numbers",
            "is_correct": False,
        },
        {
            "question": "What is the primary purpose of TCP flow control?",
            "concept": "Flow Control",
            "student_answer": "To increase transmission speed across intermediate routers",
            "correct_answer": "To prevent a fast sender from overwhelming a slow receiver's buffer",
            "is_correct": False,
        },
        {
            "question": "Which header field does a TCP receiver use to tell the sender how much buffer space it has left?",
            "concept": "Flow Control",
            "student_answer": "Receive Window (rwnd)",
            "correct_answer": "Receive Window (rwnd)",
            "is_correct": True,
        },
        {
            "question": "How does TCP congestion control differ from flow control?",
            "concept": "Congestion Control",
            "student_answer": "They are identical; both only monitor the receiver's buffer size",
            "correct_answer": "Flow control protects the receiver, while congestion control protects the intermediate network from overload",
            "is_correct": False,
        },
        {
            "question": "During TCP Slow Start, how does the congestion window (cwnd) grow each RTT before packet loss or ssthresh?",
            "concept": "Congestion Control",
            "student_answer": "It doubles exponentially every RTT",
            "correct_answer": "It doubles exponentially every RTT",
            "is_correct": True,
        },
        {
            "question": "Which protocol is better suited for live video streaming where low latency matters more than retransmitting dropped frames?",
            "concept": "TCP vs UDP",
            "student_answer": "TCP, because it guarantees every frame arrives in order",
            "correct_answer": "UDP, because it is connectionless with minimal overhead and no retransmission delay",
            "is_correct": False,
        },
        {
            "question": "Which transport protocol uses a smaller 8-byte fixed header and does not perform a handshake?",
            "concept": "TCP vs UDP",
            "student_answer": "UDP",
            "correct_answer": "UDP",
            "is_correct": True,
        },
        {
            "question": "How does TCP detect corrupted segments and recover from lost packets?",
            "concept": "TCP Characteristics",
            "student_answer": "Using a header checksum for corruption detection and sequence/ACK numbers with retransmissions for loss",
            "correct_answer": "Using a checksum, sequence/ACK numbers, and retransmissions",
            "is_correct": True,
        },
        {
            "question": "Is TCP a connection-oriented protocol that guarantees ordered byte-stream delivery?",
            "concept": "TCP Characteristics",
            "student_answer": "Yes",
            "correct_answer": "Yes",
            "is_correct": True,
        },
    ],
}

quiz_results_by_topic = {
    "tcp_001": quiz_results,
    "osi_001": {
        "student_id": "student_101",
        "topic_id": "osi_001",
        "topic_name": "OSI Model & Layering",
        "questions": [
            {
                "question": "Which OSI layer do routers operate at?",
                "concept": "Network Devices by Layer",
                "student_answer": "Data Link layer",
                "correct_answer": "Network layer (Layer 3)",
                "is_correct": False,
            },
            {
                "question": "Which layer is responsible for end-to-end reliable transport?",
                "concept": "OSI Layers",
                "student_answer": "Session layer",
                "correct_answer": "Transport layer (Layer 4)",
                "is_correct": False,
            },
        ],
    },
    "ip_001": {
        "student_id": "student_101",
        "topic_id": "ip_001",
        "topic_name": "IP Addressing & Subnetting",
        "questions": [
            {
                "question": "How many usable host addresses are in a /24 IPv4 subnet?",
                "concept": "Subnet Masks & CIDR",
                "student_answer": "256",
                "correct_answer": "254",
                "is_correct": False,
            },
            {
                "question": "Is 192.168.1.5 a public or private IP address?",
                "concept": "Private vs Public IP",
                "student_answer": "Public",
                "correct_answer": "Private",
                "is_correct": False,
            },
        ],
    },
}


def get_quiz_results_for_topic(topic_id: str | None = None, student_id: str | None = None) -> dict:
    """Return dummy quiz results for the requested topic_id, defaulting to tcp_001."""
    selected = quiz_results_by_topic.get(topic_id or "tcp_001", quiz_results)
    data = {
        **selected,
        "questions": [dict(q) for q in selected.get("questions", [])],
    }
    if student_id:
        data["student_id"] = student_id
    return data
