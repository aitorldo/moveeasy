import Link from "next/link";

export default function NotFound() {
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-bold">Página no encontrada</h1>
      <p>
        <Link href="/" className="text-blue-900 underline">
          Volver al inicio
        </Link>
      </p>
    </div>
  );
}
