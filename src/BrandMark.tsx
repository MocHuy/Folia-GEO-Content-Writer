export default function BrandMark() {
  return (
    <img
      className="brand-mark"
      src={`${import.meta.env.BASE_URL}favicon.svg`}
      width={26}
      height={26}
      alt=""
    />
  );
}

export function BrandName() {
  return <strong className="brand-name">Folia</strong>;
}
