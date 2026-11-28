import type { SelectHTMLAttributes } from 'react';
import { voices, type Settings } from './library';
import { translator, type Language } from './i18n';

export function VoiceSelect({ provider, language, ...select }: SelectHTMLAttributes<HTMLSelectElement> & {
  provider: Settings['provider'];
  language: Language;
}) {
  const options = voices[provider];
  const languages = [...new Set(options.map(option => option[2]))];
  const t = translator(language);
  return <select {...select}>
    {languages.map(group => <optgroup key={group} label={group === 'English' ? t('English') : group}>
      {options.filter(option => option[2] === group).map(([id, label]) =>
        <option key={id} value={id}>{label.replace(/\b(Male|Female)\b/, gender => t(gender as 'Male' | 'Female'))}</option>)}
    </optgroup>)}
  </select>;
}
