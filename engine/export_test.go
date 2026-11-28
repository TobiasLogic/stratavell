package engine_test

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"github.com/TobiasLogic/stratavell/engine"
	"github.com/TobiasLogic/stratavell/msg"
)

func TestExportLargeOutputs(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "exports")
	p := engine.DefaultPolicy()
	p.Budget.MaxObservationToken = 1500
	p.Retrieval.ExportDir = dir
	e := openEngine(t, p, manual())
	a := mustAgent(t, e, "s", "main")
	ctx := context.Background()
	mustAppend(t, a, msg.Text(msg.RoleUser, "go"))
	js := callAndResult(t, a, "c1", "woo_products_list", `{}`, productsJSON(40))
	wrapped := callAndResult(t, a, "c2", "excel_read", `{}`, excelOutput(60))
	var csv strings.Builder
	csv.WriteString("name,qty\n")
	for i := 0; i < 900; i++ {
		fmt.Fprintf(&csv, "item%d,%d\n", i, i%9)
	}
	tab := callAndResult(t, a, "c3", "read_file", `{"path":"stock.csv"}`, csv.String())
	log := callAndResult(t, a, "c4", "bash", `{"command":"build"}`, strings.Repeat("compiling module ok\n", 900))
	small := callAndResult(t, a, "c5", "bash", `{"command":"ls"}`, "a\nb\n")

	got, err := os.ReadFile(filepath.Join(dir, js.ID+".json"))
	if err != nil || string(got) != productsJSON(40) {
		t.Fatalf("JSON output not exported as is: %v", err)
	}
	var v map[string]any
	raw, err := os.ReadFile(filepath.Join(dir, wrapped.ID+".json"))
	if err != nil || json.Unmarshal(raw, &v) != nil || v["sheet_name"] != "RawData" {
		t.Fatalf("JSON inside a wrapper should be exported as plain JSON: %v", err)
	}
	if _, err := os.Stat(filepath.Join(dir, tab.ID+".csv")); err != nil {
		t.Fatalf("a CSV output should keep its extension: %v", err)
	}
	if _, err := os.Stat(filepath.Join(dir, log.ID+".txt")); err != nil {
		t.Fatalf("a text output should be exported as .txt: %v", err)
	}
	if m, _ := filepath.Glob(filepath.Join(dir, small.ID+".*")); len(m) != 0 {
		t.Fatal("outputs that are not externalized should not be exported")
	}
	if st, _ := os.Stat(filepath.Join(dir, js.ID+".json")); runtime.GOOS != "windows" && st.Mode().Perm() != 0o600 {
		t.Fatalf("exported files should be private to the user, got %v", st.Mode().Perm())
	}
	view, err := a.Assemble(ctx, engine.AssembleRequest{})
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(contextText(view), "full output saved as "+filepath.Join(dir, js.ID+".json")) {
		t.Fatal("the preview should name the exported file")
	}
	rep, err := e.DeleteSession(ctx, "s")
	if err != nil {
		t.Fatal(err)
	}
	if left, _ := filepath.Glob(filepath.Join(dir, "*")); len(left) != 0 || rep.Exports != 4 {
		t.Fatalf("deleting the session should remove its exports: %d left, %d reported", len(left), rep.Exports)
	}
}

func TestExportOffByDefault(t *testing.T) {
	p := engine.DefaultPolicy()
	p.Budget.MaxObservationToken = 1500
	if p.Retrieval.ExportDir != "" {
		t.Fatal("export_dir should be empty by default")
	}
	e := openEngine(t, p, manual())
	a := mustAgent(t, e, "s", "main")
	callAndResult(t, a, "c1", "woo_products_list", `{}`, productsJSON(40))
	view, err := a.Assemble(context.Background(), engine.AssembleRequest{})
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(contextText(view), "saved as") {
		t.Fatal("nothing should be exported without export_dir")
	}
	bad := engine.DefaultPolicy()
	bad.Retrieval.ExportDir = "relative/dir"
	if err := bad.Validate(); err == nil {
		t.Fatal("a relative export_dir should be refused")
	}
}
