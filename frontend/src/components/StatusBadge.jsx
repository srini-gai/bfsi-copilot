const COLORS = {
  pending:    { bg: "rgba(239,159,39,.15)",  text: "#ef9f27", label: "Pending"    },
  processing: { bg: "rgba(79,126,247,.15)",  text: "#4f7ef7", label: "Processing" },
  complete:   { bg: "rgba(45,181,138,.15)",  text: "#2db58a", label: "Complete"   },
  failed:     { bg: "rgba(226,75,74,.15)",   text: "#e24b4a", label: "Failed"     },
};

export default function StatusBadge({ status }) {
  const c = COLORS[status] || COLORS.pending;
  return (
    <span style={{
      display: "inline-block",
      padding: "2px 10px",
      borderRadius: 12,
      fontSize: 11,
      fontWeight: 600,
      letterSpacing: ".04em",
      background: c.bg,
      color: c.text,
    }}>
      {c.label}
    </span>
  );
}
