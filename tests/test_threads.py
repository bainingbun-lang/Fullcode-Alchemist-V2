import unittest

from fca.analysis.threads import detect_threads


class DetectThreadsTests(unittest.TestCase):
    def test_finds_sorted_unique_thread_and_synchronization_apis(self):
        source = (
            "std::thread worker(run);\n"
            "pthread_create(&thread, nullptr, run, nullptr);\n"
            "SDL_CreateThread(run, \"worker\", nullptr);\n"
            "HANDLE handle = CreateThread(nullptr, 0, run, nullptr, 0, nullptr);\n"
            "auto pending = std::async(std::launch::async, run);\n"
            "std::mutex mutex;\n"
            "pthread_mutex_lock(&mutex);\n"
            "SDL_LockMutex(mutex);\n"
            "CRITICAL_SECTION section;\n"
            "std::atomic<int> counter;\n"
            "std::thread duplicate(run);\n"
            "std::mutex another_mutex;\n"
        )

        self.assertEqual(detect_threads(source), {
            "apis": [
                "CreateThread",
                "SDL_CreateThread",
                "pthread_create",
                "std::async",
                "std::thread",
            ],
            "sync": [
                "CRITICAL_SECTION",
                "SDL_LockMutex",
                "pthread_mutex_lock",
                "std::atomic",
                "std::mutex",
            ],
        })

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// pthread_create std::thread SDL_CreateThread CreateThread std::async\n"
            "/* std::mutex pthread_mutex_lock SDL_LockMutex\n"
            "   CRITICAL_SECTION std::atomic */\n"
            "const char *quoted = \"std::thread std::mutex SDL_CreateThread\";\n"
            "const char *escaped = \"\\\" std::async CRITICAL_SECTION\";\n"
            "const char *raw = R\"tag(pthread_create pthread_mutex_lock)tag\";\n"
            "const wchar_t *wide = LR\"sdl(SDL_LockMutex std::atomic)sdl\";\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_threads(source), {"apis": [], "sync": []})

    def test_detects_each_supported_name_in_its_own_category(self):
        cases = {
            "pthread_create": "apis",
            "std::thread": "apis",
            "SDL_CreateThread": "apis",
            "CreateThread": "apis",
            "std::async": "apis",
            "std::mutex": "sync",
            "pthread_mutex_lock": "sync",
            "SDL_LockMutex": "sync",
            "CRITICAL_SECTION": "sync",
            "std::atomic": "sync",
        }

        for name, category in cases.items():
            with self.subTest(name=name):
                result = detect_threads(f"{name} value;\n")
                self.assertEqual(result[category], [name])
                other_category = "sync" if category == "apis" else "apis"
                self.assertEqual(result[other_category], [])

    def test_ignores_longer_identifiers_and_similar_names(self):
        source = (
            "int pthread_create_extra = 0;\n"
            "int prefix_pthread_create = 0;\n"
            "int std::thread_pool = 0;\n"
            "int mystd::thread = 0;\n"
            "int SDL_CreateThreadWithStackSize = 0;\n"
            "int CreateThreadEx = 0;\n"
            "int std::async_task = 0;\n"
            "int std::mutex_like = 0;\n"
            "int pthread_mutex_lock_extra = 0;\n"
            "int prefix_SDL_LockMutex = 0;\n"
            "int CRITICAL_SECTION_EXTRA = 0;\n"
            "int std::atomic_bool = 0;\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_threads(source), {"apis": [], "sync": []})

    def test_empty_and_unrelated_sources_have_no_detections(self):
        self.assertEqual(detect_threads(""), {"apis": [], "sync": []})
        self.assertEqual(
            detect_threads("std::jthread worker(run); SDL_WaitThread(worker, nullptr);\n"),
            {"apis": [], "sync": []},
        )


if __name__ == "__main__":
    unittest.main()
