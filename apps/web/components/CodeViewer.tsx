"use client";
import dynamic from "next/dynamic";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => <div className="muted" style={{ padding: 16 }}>Loading editor…</div>,
});

export default function CodeViewer({
  value,
  language,
  height = 460,
}: {
  value: string;
  language: string;
  height?: number;
}) {
  return (
    <MonacoEditor
      height={height}
      theme="vs-dark"
      language={language}
      value={value}
      options={{
        readOnly: true,
        minimap: { enabled: false },
        fontSize: 13,
        scrollBeyondLastLine: false,
        renderLineHighlight: "none",
        wordWrap: "on",
      }}
    />
  );
}
