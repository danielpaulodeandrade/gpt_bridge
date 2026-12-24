
import unittest

from gpt_bridge.read_probe import extract_request_context


class ExtractRequestContextTests(unittest.TestCase):
    def test_extracts_user_input_block(self):
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "<system-reminder>\n"
                        "- Primary working directory: H:\\Projetos\\gpt_bridge\n"
                        "</system-reminder>\n"
                        "<user_input>\n"
                        "Leia README.md e faça um resumo.\n"
                        "</user_input>"
                    ),
                }
            ]
        }

        prompt, workspace = extract_request_context(payload)

        self.assertEqual(prompt, "Leia README.md e faça um resumo.")
        self.assertEqual(workspace, r"H:\Projetos\gpt_bridge")


    def test_uses_last_user_message_when_user_input_is_absent(self):
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": "Leia README.md e faça um resumo.",
                }
            ]
        }

        prompt, workspace = extract_request_context(payload)

        self.assertEqual(prompt, "Leia README.md e faça um resumo.")
        self.assertIsNone(workspace)

    def test_rejects_multiple_user_input_blocks(self):
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "<user_input>Primeiro pedido</user_input>\n"
                        "<user_input>Segundo pedido</user_input>"
                    ),
                }
            ]
        }

        with self.assertRaises(ValueError):
            extract_request_context(payload)

    def test_rejects_empty_user_input(self):
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": "<user_input>   </user_input>",
                }
            ]
        }

        with self.assertRaises(ValueError):
            extract_request_context(payload)

if __name__ == "__main__":
    unittest.main()
