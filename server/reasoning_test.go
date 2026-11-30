package server_test

import (
	"strings"
	"testing"
)

func TestHTTPReasoningField(t *testing.T) {
	ts, _ := setup(t, "")
	base := "/v1/sessions/r/agents/main"
	call(t, ts, "POST", "/v1/sessions", "", map[string]any{"id": "r"})
	call(t, ts, "POST", "/v1/sessions/r/agents", "", map[string]any{"id": "main"})
	msgs := []map[string]any{
		{"role": "user", "parts": []map[string]any{{"type": "text", "text": "check a and b"}}},
		{"role": "assistant", "parts": []map[string]any{
			{"type": "thinking", "text": "check both at once", "provider": "openai"},
			{"type": "tool_call", "tool_call_id": "c1", "tool_name": "check", "input": map[string]any{"k": "a"}},
			{"type": "tool_call", "tool_call_id": "c2", "tool_name": "check", "input": map[string]any{"k": "b"}},
		}},
		{"role": "tool", "parts": []map[string]any{{"type": "tool_result", "tool_call_id": "c1", "tool_name": "check", "text": "a ok"}}},
		{"role": "tool", "parts": []map[string]any{{"type": "tool_result", "tool_call_id": "c2", "tool_name": "check", "text": "b ok"}}},
	}
	if code, out := call(t, ts, "POST", base+"/events", "", map[string]any{"messages": msgs}); code != 200 {
		t.Fatalf("append: %d %v", code, out)
	}
	_, plain := call(t, ts, "POST", base+"/assemble", "", map[string]any{"format": "openai", "model": "m"})
	if strings.Contains(toJSON(plain["request"]), "check both at once") {
		t.Fatal("reasoning must stay out of OpenAI requests unless reasoning_field is set")
	}
	code, out := call(t, ts, "POST", base+"/assemble", "", map[string]any{"format": "openai", "model": "m", "reasoning_field": "reasoning"})
	if code != 200 {
		t.Fatalf("assemble: %d %v", code, out)
	}
	var found bool
	for _, m := range out["request"].(map[string]any)["messages"].([]any) {
		mm := m.(map[string]any)
		if mm["role"] == "assistant" {
			found = mm["reasoning"] == "check both at once" && len(mm["tool_calls"].([]any)) == 2 && mm["reasoning_content"] == nil
		}
	}
	if !found {
		t.Fatalf("assistant reasoning not rendered: %s", toJSON(out["request"]))
	}
	if code, _ := call(t, ts, "POST", base+"/assemble", "", map[string]any{"format": "openai", "reasoning_field": "thoughts"}); code != 400 {
		t.Fatalf("unknown reasoning_field: %d", code)
	}
}
