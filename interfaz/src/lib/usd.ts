const USD = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 4 });

/** Dólares a partir de la cadena decimal del servidor (Intl la acepta tal cual, sin pasar por flotante). */
export function formatearUSD(valor: string): string {
  return USD.format(valor as unknown as number);
}
