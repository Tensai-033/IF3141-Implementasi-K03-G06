/** @odoo-module **/

/**
 * Utilitas pemformatan umum untuk Frontend POS dan Dashboard Restoran.
 */

export function formatRupiah(amount) {
    if (!amount && amount !== 0) {
        return "Rp 0";
    }
    return "Rp " + Math.round(amount).toLocaleString("id-ID");
}

export function getCurrentTimestampWib(date = new Date()) {
    const timeString =
        date.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }) + " WIB";
    const dateString = date.toLocaleDateString("id-ID", {
        day: "numeric",
        month: "short",
        year: "numeric",
    });
    return { dateString, timeString, full: `${dateString}, ${timeString}` };
}
