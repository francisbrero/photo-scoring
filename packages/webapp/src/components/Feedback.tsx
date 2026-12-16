// Provider output is untrusted text. Render emphasis without parsing HTML.
export function Feedback({ text }: { text: string }) {
  return (
    <span className="whitespace-pre-line">
      {text
        .replaceAll(' | ', '\n')
        .split(/\*\*([^*]+)\*\*/g)
        .map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part))}
    </span>
  );
}
