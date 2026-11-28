package engine

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
)

func exportFile(id, text string) (string, []byte) {
	s := strings.TrimSpace(text)
	if s != "" && (s[0] == '{' || s[0] == '[') {
		if _, ok := decodeJSON(s); ok {
			return id + ".json", []byte(text)
		}
	}
	if v, ok := decodeJSONPayload(text); ok {
		if b, err := json.MarshalIndent(v, "", " "); err == nil {
			return id + ".json", b
		}
	}
	if r, ok := delimitedRecords(text); ok && r.kind == shapeTable && !strings.HasPrefix(s, "|") {
		lines := strings.SplitN(text, "\n", 2)
		if strings.Contains(lines[0], "\t") {
			return id + ".tsv", []byte(text)
		}
		return id + ".csv", []byte(text)
	}
	return id + ".txt", []byte(text)
}

func (a *Agent) exportOutput(id, text string) string {
	dir := a.pol.Retrieval.ExportDir
	if dir == "" {
		return ""
	}
	name, data := exportFile(id, text)
	if err := os.MkdirAll(dir, 0o700); err != nil {
		a.e.metrics.inc("export_errors", 1)
		return ""
	}
	p := filepath.Join(dir, name)
	if err := os.WriteFile(p, data, 0o600); err != nil {
		a.e.metrics.inc("export_errors", 1)
		return ""
	}
	a.e.metrics.inc("exports", 1)
	return p
}

func (e *Engine) exportPaths(ctx context.Context, q queryer, where string, args ...any) []string {
	rows, err := q.QueryContext(ctx, "SELECT json_extract(meta, '$.export_path') FROM events WHERE "+where+" AND json_extract(meta, '$.export_path') IS NOT NULL", args...)
	if err != nil {
		return nil
	}
	defer rows.Close()
	var out []string
	for rows.Next() {
		var p string
		if rows.Scan(&p) == nil && p != "" {
			out = append(out, p)
		}
	}
	return out
}

func removeExports(paths []string) int {
	n := 0
	for _, p := range paths {
		if os.Remove(p) == nil {
			n++
		}
	}
	return n
}
