export default function BrandMark({ size = "md" }) {
  const sizeClass = {
    md: "h-10 w-10",
    lg: "h-16 w-16",
    xl: "h-28 w-28",
  }[size] || "h-10 w-10";

  return (
    <img
      className={`brand-mark ${sizeClass}`}
      src="/myhub-logo.png"
      alt="MyHub"
      loading="eager"
    />
  );
}
