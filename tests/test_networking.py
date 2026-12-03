import unittest

from fca.analysis.networking import detect_networking


class DetectNetworkingTests(unittest.TestCase):
    def test_finds_sorted_unique_apis_and_requires_internet(self):
        source = (
            "listen(server, 4);\n"
            "CURL *curl = curl_easy_init();\n"
            "SDLNet_Init();\n"
            "WSAStartup(MAKEWORD(2, 2), &data);\n"
            "connect(client, address, address_size);\n"
            "bind(server, address, address_size);\n"
            "int descriptor = socket(AF_INET, SOCK_STREAM, 0);\n"
            "connect(client, address, address_size);\n"
        )

        self.assertEqual(detect_networking(source), {
            "apis": [
                "SDLNet_Init",
                "WSAStartup",
                "bind",
                "connect",
                "curl_easy_init",
                "listen",
                "socket",
            ],
            "needs_internet": True,
        })

    def test_each_supported_call_enables_internet(self):
        for api in (
            "socket",
            "connect",
            "bind",
            "listen",
            "WSAStartup",
            "SDLNet_Init",
            "curl_easy_init",
        ):
            with self.subTest(api=api):
                result = detect_networking(f"{api} ();\n")

                self.assertEqual(result["apis"], [api])
                self.assertTrue(result["needs_internet"])

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// socket(AF_INET, SOCK_STREAM, 0);\n"
            "/* connect(client, address, size);\n"
            "   bind(server, address, size); */\n"
            "const char *message = \"listen(server, 4); WSAStartup();\";\n"
            "const char *escaped = \"\\\" SDLNet_Init();\";\n"
            "const char *raw = R\"net(curl_easy_init();)net\";\n"
            "const wchar_t *wide = LR\"net(socket();)net\";\n"
            "char initial = 'c';\n"
        )

        self.assertEqual(detect_networking(source), {
            "apis": [],
            "needs_internet": False,
        })

    def test_ignores_longer_identifiers_and_non_call_references(self):
        source = (
            "my_socket(AF_INET, SOCK_STREAM, 0);\n"
            "connection(client);\n"
            "rebind(server);\n"
            "listener(server);\n"
            "WSAStartupExtra();\n"
            "SDLNet_Initialize();\n"
            "curl_easy_initiate();\n"
            "int socket = 0;\n"
            "auto open_connection = connect;\n"
            "auto binding = &bind;\n"
            "int listen = 4;\n"
        )

        self.assertEqual(detect_networking(source), {
            "apis": [],
            "needs_internet": False,
        })

    def test_ignores_qualified_unrelated_cpp_calls(self):
        source = (
            "auto callback = std::bind(handler, value);\n"
            "QObject::connect(sender, signal, receiver, slot);\n"
            "client.listen();\n"
            "peer->connect(endpoint);\n"
        )

        self.assertEqual(detect_networking(source), {
            "apis": [],
            "needs_internet": False,
        })

    def test_accepts_global_socket_calls_and_empty_input(self):
        result = detect_networking("int descriptor = ::socket(AF_INET, SOCK_STREAM, 0);\n")

        self.assertEqual(result, {
            "apis": ["socket"],
            "needs_internet": True,
        })
        self.assertEqual(detect_networking(""), {
            "apis": [],
            "needs_internet": False,
        })


if __name__ == "__main__":
    unittest.main()
