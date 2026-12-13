import unittest
from types import SimpleNamespace

from hermex_mcp_apps.host import call_tool, list_apps, list_catalog, read_app
from hermex_mcp_apps.policy import HostError, allowlist_from_config, handler_envelope, is_app_mime, resource_uri


class AllowlistTests(unittest.TestCase):
    def test_missing_config_denies(self) -> None:
        self.assertEqual(allowlist_from_config({}), [])
        self.assertEqual(allowlist_from_config({"plugins": {"entries": {"hermex-mcp-apps": {}}}}), [])

    def test_named_servers_are_allowed(self) -> None:
        config = {"plugins": {"entries": {"hermex-mcp-apps": {"mcp_allowlist": ["mail", "docs"]}}}}
        self.assertEqual(allowlist_from_config(config), ["mail", "docs"])


class ResourceRuleTests(unittest.TestCase):
    def test_app_mime(self) -> None:
        self.assertTrue(is_app_mime("text/html;profile=mcp-app"))
        self.assertFalse(is_app_mime("text/html"))
        self.assertFalse(is_app_mime("text/plain;profile=mcp-app"))

    def test_resource_uri_keys(self) -> None:
        self.assertEqual(resource_uri({"ui": {"resourceUri": "ui://counter/app"}}), "ui://counter/app")
        self.assertEqual(resource_uri({"ui/resourceUri": "ui://legacy/app"}), "ui://legacy/app")
        self.assertIsNone(resource_uri({"ui": {"resourceUri": "https://example.com"}}))


class HostTests(unittest.TestCase):
    def test_list_skips_tools_without_a_ui_resource(self) -> None:
        task = SimpleNamespace(session=object(), _tools=[
            SimpleNamespace(name="increment", description="add", meta={"ui": {"resourceUri": "ui://counter/app"}}, annotations={"readOnlyHint": False}),
            SimpleNamespace(name="plain", description="no ui", meta={}),
        ])
        listed = list_apps("mail", allowlist=["mail"], connected=lambda name: task)
        self.assertEqual(listed["tools"], [{
            "name": "increment",
            "description": "add",
            "readOnly": False,
            "resourceUri": "ui://counter/app",
        }])

    def test_catalog_skips_a_server_that_is_not_connected(self) -> None:
        live = SimpleNamespace(session=object(), _tools=[
            SimpleNamespace(name="increment", description="", meta={"ui": {"resourceUri": "ui://counter/app"}}, annotations={}),
        ])

        def connected(name: str):
            if name == "down":
                return None
            return live

        catalog = list_catalog(allowlist=["down", "mail"], connected=connected)
        self.assertEqual([tool["server"] for tool in catalog["tools"]], ["mail"])

    def test_denied_server_never_connects(self) -> None:
        def connected(name: str):
            raise AssertionError(name)

        with self.assertRaises(HostError) as caught:
            list_apps("mail", allowlist=[], connected=connected)
        self.assertEqual(caught.exception.status, 403)

    def test_read_rejects_a_non_app_document(self) -> None:
        task = SimpleNamespace(session=object(), _tools=[])
        result = SimpleNamespace(contents=[SimpleNamespace(text="<p>hi</p>", mime_type="text/html")], meta={})
        with self.assertRaises(HostError) as caught:
            read_app("mail", "ui://counter/app", allowlist=["mail"], connected=lambda name: task, reader=lambda task, uri: result)
        self.assertEqual(caught.exception.status, 415)

    def test_read_returns_app_html_and_meta(self) -> None:
        task = SimpleNamespace(session=object(), _tools=[])
        result = SimpleNamespace(
            contents=[SimpleNamespace(text="<p>count</p>", mime_type="text/html;profile=mcp-app")],
            meta={"ui": {"csp": {"connectDomains": ["https://cdn.example"]}}},
        )
        body = read_app("mail", "ui://counter/app", allowlist=["mail"], connected=lambda name: task, reader=lambda task, uri: result)
        self.assertEqual(body["contents"][0]["text"], "<p>count</p>")
        self.assertEqual(body["meta"]["ui"]["csp"]["connectDomains"], ["https://cdn.example"])

    def test_read_takes_csp_from_the_content_block(self) -> None:
        task = SimpleNamespace(session=object(), _tools=[])
        result = SimpleNamespace(
            contents=[SimpleNamespace(
                text="<p>globe</p>",
                mime_type="text/html;profile=mcp-app",
                meta={"ui": {"csp": {"resourceDomains": ["https://cesium.com"]}}},
            )],
            meta=None,
        )
        body = read_app("mail", "ui://counter/app", allowlist=["mail"], connected=lambda name: task, reader=lambda task, uri: result)
        self.assertEqual(body["meta"]["ui"]["csp"]["resourceDomains"], ["https://cesium.com"])

    def test_read_rejects_http_uris(self) -> None:
        def connected(name: str):
            raise AssertionError(name)

        with self.assertRaises(HostError) as caught:
            read_app("mail", "https://example.com", allowlist=["mail"], connected=connected, reader=lambda task, uri: None)
        self.assertEqual(caught.exception.status, 400)

    def test_call_uses_the_trust_gate_handler(self) -> None:
        seen = {}

        def invoke(server: str, name: str, arguments: dict) -> str:
            seen["call"] = (server, name, arguments)
            return '{"result": "ok", "structuredContent": {"count": 1}}'

        task = SimpleNamespace(session=object(), _tools=[SimpleNamespace(name="increment")])
        body = call_tool("mail", "increment", {"by": 1}, allowlist=["mail"], connected=lambda name: task, invoke=invoke)
        self.assertEqual(seen["call"], ("mail", "increment", {"by": 1}))
        self.assertEqual(body["structuredContent"]["count"], 1)

    def test_call_refuses_a_tool_the_server_did_not_list(self) -> None:
        task = SimpleNamespace(session=object(), _tools=[SimpleNamespace(name="increment")])

        def invoke(server: str, name: str, arguments: dict) -> str:
            raise AssertionError("raw call")

        with self.assertRaises(HostError) as caught:
            call_tool("mail", "reset", {}, allowlist=["mail"], connected=lambda name: task, invoke=invoke)
        self.assertEqual(caught.exception.status, 404)

    def test_handler_error_stays_a_failure(self) -> None:
        self.assertEqual(handler_envelope('{"error": "denied"}'), {"ok": False, "error": "denied"})

    def test_catalog_keeps_servers_when_one_connect_fails(self) -> None:
        live = SimpleNamespace(session=object(), _tools=[
            SimpleNamespace(name="show-map", description="", meta={"ui": {"resourceUri": "ui://cesium-map/mcp-app.html"}}, annotations={}),
        ])

        def connected(name: str):
            if name == "trendtrack":
                raise TimeoutError("slow")
            return live

        catalog = list_catalog(allowlist=["trendtrack", "map"], connected=connected)
        self.assertEqual(catalog["tools"][0]["resourceUri"], "ui://cesium-map/mcp-app.html")


if __name__ == "__main__":
    unittest.main()
