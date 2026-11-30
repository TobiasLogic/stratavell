package openai

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/TobiasLogic/stratavell/engine"
	"github.com/TobiasLogic/stratavell/msg"
)

func reasoningContext(keep bool, provider string) *engine.Context {
	return &engine.Context{Messages: []engine.AMessage{
		{Role: msg.RoleUser, Parts: []msg.Part{{Type: msg.PartText, Text: "go"}}},
		{Role: msg.RoleAssistant, KeepThinking: keep, Parts: []msg.Part{
			{Type: msg.PartThinking, Text: "list both, then compare", Provider: provider},
			{Type: msg.PartToolCall, ToolCallID: "a", ToolName: "ls", Input: json.RawMessage(`{}`)},
			{Type: msg.PartToolCall, ToolCallID: "b", ToolName: "ls", Input: json.RawMessage(`{}`)},
		}},
		{Role: msg.RoleTool, Parts: []msg.Part{{Type: msg.PartToolResult, ToolCallID: "a", Text: "x"}}},
		{Role: msg.RoleTool, Parts: []msg.Part{{Type: msg.PartToolResult, ToolCallID: "b", Text: "y"}}},
	}}
}

func TestReasoningRender(t *testing.T) {
	r, err := Render(reasoningContext(true, "openai"), Options{Reasoning: ReasoningField})
	if err != nil {
		t.Fatal(err)
	}
	am := r.Messages[1]
	if am.Reasoning == nil || *am.Reasoning != "list both, then compare" || am.ReasoningContent != nil || len(am.ToolCalls) != 2 {
		t.Fatalf("reasoning field: %+v", am)
	}
	r, _ = Render(reasoningContext(true, ""), Options{Reasoning: ReasoningContentField})
	if am := r.Messages[1]; am.ReasoningContent == nil || am.Reasoning != nil {
		t.Fatalf("reasoning_content field: %+v", am)
	}
	for _, tc := range []struct {
		keep     bool
		provider string
		field    string
	}{{false, "openai", ReasoningField}, {true, "anthropic", ReasoningField}, {true, "openai", ""}} {
		r, _ := Render(reasoningContext(tc.keep, tc.provider), Options{Reasoning: tc.field})
		b, _ := json.Marshal(r)
		if strings.Contains(string(b), "compare") {
			t.Fatalf("reasoning sent for keep=%v provider=%q field=%q: %s", tc.keep, tc.provider, tc.field, b)
		}
	}
	if _, err := Render(reasoningContext(true, "openai"), Options{Reasoning: "thoughts"}); err == nil {
		t.Fatal("unknown reasoning field accepted")
	}
}

func TestReasoningParse(t *testing.T) {
	for _, body := range []string{
		`{"choices":[{"message":{"content":null,"reasoning_content":"plan","tool_calls":[{"id":"t","type":"function","function":{"name":"ls","arguments":"{}"}}]}}]}`,
		`{"choices":[{"message":{"content":null,"reasoning":"plan","tool_calls":[{"id":"t","type":"function","function":{"name":"ls","arguments":"{}"}}]}}]}`,
	} {
		var resp Response
		if err := json.Unmarshal([]byte(body), &resp); err != nil {
			t.Fatal(err)
		}
		m, _, err := Parse(resp)
		if err != nil || len(m.Parts) != 2 || m.Parts[0].Type != msg.PartThinking || m.Parts[0].Text != "plan" || m.Parts[0].Provider != "openai" {
			t.Fatalf("parse %s: %+v %v", body, m, err)
		}
		if err := m.Validate(); err != nil {
			t.Fatal(err)
		}
	}
}
