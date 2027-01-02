// Finds a country while the user types. Nothing is imported here, so that
// tests/countries.test.mjs can run it alone.

export type Country = { id: string; name: string; also: string[] }

/** Without accents and capitals, so that "osterreich" finds Österreich. */
const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim()

/** List the countries that fit what was typed: names first, then other names such as "UK", then later words. */
export function findCountries<T extends Country>(all: T[], typed: string): T[] {
  const wanted = plain(typed)
  if (!wanted) return all
  const rank = ({ name, also }: T) => {
    if (plain(name).startsWith(wanted)) return 0
    if (also.some((other) => plain(other).startsWith(wanted))) return 1
    return [name, ...also].some((other) => plain(other).includes(` ${wanted}`)) ? 2 : 3
  }
  return all
    .map((country) => ({ country, place: rank(country) }))
    .filter(({ place }) => place < 3)
    .sort((a, b) => a.place - b.place) // equal ones stay in the order of the alphabet
    .map(({ country }) => country)
}

/** The country whose whole name was typed, so that it can be chosen without a click. */
export function fullName<T extends Country>(all: T[], typed: string): T | undefined {
  return all.find(({ name }) => plain(name) === plain(typed))
}
