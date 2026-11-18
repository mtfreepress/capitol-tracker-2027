import React, { Component } from 'react';
import { css } from '@emotion/react';
import TextInput from './TextInput';
import Link from '../InternalLink';

const standardize = string => string.toUpperCase().replace(/ /g, '');
const expandBillIndexRow = row => Array.isArray(row)
    ? { key: row[0], identifier: row[1], title: row[2] }
    : row;

class BillLookup extends Component {
    constructor(props) {
        super(props);
        this.state = {
            error: false,
            billsFound: []
        };

        this.refIdInput = React.createRef();
        this.refTitleInput = React.createRef();

        this.searchByIdentifier = this.searchByIdentifier.bind(this);
        this.searchByTitle = this.searchByTitle.bind(this);
    }

    searchByIdentifier(input) { return this.search(input, 'identifier'); }
    searchByTitle(input) { return this.search(input, 'title'); }

    async search(input, field) {
        this.latestSearch = { input, field };
        const sequence = this.searchSequence = (this.searchSequence || 0) + 1;
        (field === 'identifier' ? this.refTitleInput : this.refIdInput).current.reset();
        if (input.length < (field === 'identifier' ? 1 : 3)) {
            this.setState({ billsFound: [], error: false });
            return;
        }
        try {
            const rows = this.props.loadBills ? await this.props.loadBills() : this.props.bills;
            if (sequence !== this.searchSequence) return;
            let billsFound = rows.map(expandBillIndexRow).filter(bill => standardize(bill[field]).includes(standardize(input)));
            if (field === 'identifier') billsFound.sort((a, b) => a.identifier.length - b.identifier.length);
            this.setState({ billsFound: billsFound.slice(0, 10), error: false });
        } catch {
            if (sequence === this.searchSequence) this.setState({ billsFound: [], error: true });
        }
    }

    render() {
        const { billsFound } = this.state;
        return (
            <div>
                <div css={labelCss}>Type to search by number</div>
                <TextInput
                    handleInput={this.searchByIdentifier}
                    placeholder='e.g., "100" or "HB 100"'
                    ref={this.refIdInput}
                />

                <div css={labelCss}>Type to search by words in bill title</div>
                <TextInput
                    handleInput={this.searchByTitle}
                    placeholder='e.g., "budget," "tax," or "coal"'
                    ref={this.refTitleInput}
                />

                {this.state.error && <div role="alert">Search is temporarily unavailable. <button onClick={() => this.search(this.latestSearch.input, this.latestSearch.field)}>Try again</button></div>}
                <div css={resultContainer}>
                    {billsFound.length > 0 ? (
                        billsFound.map(bill => <BillEntry key={bill.key} bill={bill} />)
                    ) : (
                        <div css={placeholderCss}>Search results</div>
                    )}
                </div>
            </div>
        );
    }
}

const resultContainer = css`
    padding-top: 1px;
    padding-bottom: 1px;
    min-height: 8em;
    background-color: #eee;
`;

const placeholderCss = css`
    display: flex;
    height: 8em;
    color: #aaa;
    text-transform: uppercase;
    justify-content: center;
    align-items: center;
`;

const resultItem = css`
    flex: 1 1 190px;
    margin: 0.5em;
    border: 1px solid #806F47;
    background-color: #eae3d4;
    padding: 0.5em;
`;

const labelCss = css`
    margin-bottom: 0.2em;
`;

const BillEntry = ({ bill }) => {
    const { key, identifier, title } = bill;
    return (
        <div css={resultItem}>
            <div>
                <Link href={`/bills/${key}`} prefetch={false}>{identifier}:</Link> {title}
            </div>
        </div>
    );
};

export default BillLookup;
