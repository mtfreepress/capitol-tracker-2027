import { sessionYear } from '../config/session';
import React from "react"
import ReactMarkdown from 'react-markdown'
import Layout from '../design/Layout'
import NewsletterSignup from "../components/NewsletterSignup"
import ContactUs from "../components/ContactUs"
import { getParticipation, withShellData } from '../lib/server-data'

const Participate = ({ text }) => {
    return (
        <div>
            <Layout
                 relativePath='/participation'
                 pageTitle={`Participate | ${sessionYear} MTFP Capitol Tracker`}
                 pageDescription="An archived guide to participating in the Montana Legislature."
                 socialTitle={`Participate | ${sessionYear} MTFP Capitol Tracker`}
                 socialDescription="An archived guide to participating in the Montana Legislature."
            >
                <h1 id="participation">Participating in the Legislature</h1>
                <div className="note">Compiled by Amanda Eggert</div>
                <ReactMarkdown>{text}</ReactMarkdown>
                <NewsletterSignup />
                <ContactUs />
            </Layout>
        </div>
    )
}

export async function getStaticProps() {
    const participationData = getParticipation();
    const { text } = participationData;

    return {
        props: withShellData({
            text,
        }),
    };
}

export default Participate;
