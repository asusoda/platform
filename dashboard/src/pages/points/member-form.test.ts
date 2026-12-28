import { describe, expect, it } from 'vitest';
import { changedDetails } from './member-form';

describe('changedDetails', () => {
  const member = { name: 'Ada', asu_id: null, academic_standing: 'Junior', major: null };

  it('sends no field that did not change', () => {
    expect(changedDetails(member, { name: 'Ada', asu_id: '', academic_standing: 'Junior', major: '' })).toEqual({});
  });

  it('sends a changed field, and null for a field made empty', () => {
    expect(changedDetails(member, { name: 'Ada', asu_id: '1234', academic_standing: '', major: '' })).toEqual({
      asu_id: '1234',
      academic_standing: null,
    });
  });

  it('treats whitespace as empty and ignores padding', () => {
    expect(changedDetails(member, { name: ' Ada ', asu_id: '', academic_standing: '   ', major: '' })).toEqual({
      academic_standing: null,
    });
  });
});
