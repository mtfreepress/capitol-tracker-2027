import React, { Component } from 'react';
import { css } from '@emotion/react';
import Link from '../InternalLink';
import { cleanPhoneString } from '../../config/utils';
import TextInput from './TextInput';

const standardize = (string) => string.toUpperCase().replace(' ', '').replace('-', '');
const expandLawmakerIndexRow = row => Array.isArray(row)
    ? {
        key: row[0],
        title: row[1],
        name: row[2],
        party: row[3],
        district: row[4],
        locale: row[5],
        phone: row[6],
        email: row[7],
        isActive: Boolean(row[8]),
    }
    : row;

class LawmakerLookup extends Component {
    constructor(props) {
        super(props);
        this.state = {
            lawmakersFound: [], error: false,
        };

        this.searchByName = this.searchByName.bind(this);
    }

    async searchByName(input) {
        this.latestSearch = input;
        const sequence = this.searchSequence = (this.searchSequence || 0) + 1;
        if (input.length < 3) {
            this.setState({ lawmakersFound: [], error: false });
            return;
        }
        try {
            const rows = this.props.loadLawmakers ? await this.props.loadLawmakers() : this.props.lawmakers;
            if (sequence !== this.searchSequence) return;
            const lawmakersFound = rows.map(expandLawmakerIndexRow).filter(lawmaker => standardize(lawmaker.name).includes(standardize(input)));
            this.setState({ lawmakersFound, error: false });
        } catch {
            if (sequence === this.searchSequence) this.setState({ lawmakersFound: [], error: true });
        }
    }

    render() {
        const { lawmakersFound } = this.state;
        return (
            <div>
                <div css={labelCss}>Type to search by name</div>
                <TextInput
                    handleInput={this.searchByName}
                    placeholder='e.g., Matt Regier'
                />
                {this.state.error && <div role="alert">Search is temporarily unavailable. <button onClick={() => this.searchByName(this.latestSearch)}>Try again</button></div>}
                <div css={resultContainer}>
                    {lawmakersFound.map((lawmaker) => (
                        <LawmakerEntry key={lawmaker.key} lawmaker={lawmaker} />
                    ))}
                    {lawmakersFound.length === 0 && <div css={placeholderCss}>Search results</div>}
                </div>
            </div>
        );
    }
}

const inactiveBadge = css`
  font-size: 0.7em;
  background-color: #e74c3c;
  color: white;
  padding: 2px 5px;
  border-radius: 3px;
  margin-left: 5px;
  vertical-align: middle;
`;

const resultContainer = css`
    display: flex;
    flex-wrap: wrap;
    padding-bottom: 1px;
    min-height: 8em;
    background-color: #eee;
`;
const resultItem = css`
    flex: 1 1 190px;
    margin: 0.5em;
    padding: 0.5em;
    max-width: 200px;
    border: 1px solid #806F47;
    background-color: #eae3d4;
`;
const placeholderCss = css`
    display: flex;
    height: 8em;
    color: #aaa;
    width: 100%;
    text-transform: uppercase;
    justify-content: center;
    align-items: center;
`;
const resultLabel = css`
    font-weight: bold;
`;
const resultName = css`
    font-size: 1.2em;
    font-weight: bold;
`;
const labelCss = css`margin-bottom: 0.2em;`;

const LawmakerEntry = ({ lawmaker }) => {
    const { key, title, name, party, district, locale, phone, email, isActive } = lawmaker;
    return (
      <div css={resultItem}>
        <div css={resultLabel}>{district}</div>
        <div css={resultName}>
          <Link href={`/lawmakers/${key}`} prefetch={false}>{title} {name}</Link>
          {!isActive && <span css={inactiveBadge}>Inactive</span>}
        </div>
        <div>({party}{locale ? ` - ${locale}` : ''})</div>
        {phone && <div><a href={`tel:${cleanPhoneString(phone)}`}>{phone}</a></div>}
        {email && <div><a href={`mailto:${email}`}>{email}</a></div>}
      </div>
    );
  };

export default LawmakerLookup;
