package engine_test

import (
	"context"
	"testing"

	"github.com/TobiasLogic/stratavell/engine"
	"github.com/TobiasLogic/stratavell/msg"
)

func TestSearchFindsNonASCIIWords(t *testing.T) {
	e := openEngine(t, smallPolicy(16000))
	a := mustAgent(t, e, "s", "a")
	ctx := context.Background()
	cases := []struct{ text, query string }{
		{"the frobnicator listens on port 8443", "frobnicator"},
		{"Le rendez-vous est au château demain matin", "château"},
		{"Die Größenordnung der Messung ist wichtig", "Größenordnung"},
		{"كلمة السر هي ياسمين", "ياسمين"},
		{"Пароль для сервера: черёмуха", "черёмуха"},
		{"Ο κωδικός είναι θάλασσα", "θάλασσα"},
		{"项目代号 青龙 已确认", "青龙"},
		{"परियोजना का नाम हिमालय है", "हिमालय"},
		{"コードネームは さくら です", "さくら"},
		{"암호는 무지개 입니다", "무지개"},
		{"we met at the old cafe near the station", "café"},
		{"the café on the corner closes at nine", "cafe"},
	}
	refs := make([]engine.EventRef, len(cases))
	for i, c := range cases {
		refs[i] = mustAppend(t, a, msg.Text(msg.RoleUser, c.text))
	}
	for i, c := range cases {
		hits, err := a.Search(ctx, c.query, engine.SearchFilters{}, 10)
		if err != nil {
			t.Fatalf("%q: %v", c.query, err)
		}
		found := false
		for _, h := range hits {
			found = found || h.ID == refs[i].ID
		}
		if !found {
			t.Errorf("search %q did not find %q (%d hits)", c.query, c.text, len(hits))
		}
	}
	hits, err := a.Search(ctx, "?!… — ...", engine.SearchFilters{}, 10)
	if err != nil || len(hits) != 0 {
		t.Fatalf("punctuation-only query: %v %v", err, hits)
	}
}
