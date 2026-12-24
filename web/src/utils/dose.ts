// Ways of writing a dose that are easily misread, from ISMP's list of error-prone
// abbreviations, symbols and dose designations. It only suggests: the text is the sender's.

export function doseHint(text: string): string | null {
  const safer = text
    // ".5" can be read as "5"
    .replace(/(^|[\s([/=:x×–-])\.(?=\d)/g, '$10.')
    // "5.0" can be read as "50"
    .replace(/(?<![\d.])(\d+)\.(\d*[1-9])?0+(?!\d|\.\d)/g, (_, whole: string, part?: string) =>
      part ? `${whole}.${part}` : whole,
    )
    // "µg" can be read as "mg". No \b: it does not work beside a Greek letter.
    .replace(/(\d)\s*[µμ]g(?!\p{L})/giu, '$1 mcg')
    .replace(/(?<!\p{L})[µμ]g(?!\p{L})/giu, 'mcg')
    // "U" and "IU" can be read as a zero or a four, or as "IV". Only after a number.
    .replace(/(\d)\s*(?:i\.u\.|iu|u)(?![\p{L}\d])/giu, '$1 units')
  return safer === text ? null : `Safer written as "${safer.trim()}"`
}
