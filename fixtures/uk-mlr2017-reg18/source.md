# Money Laundering Regulations 2017, regulations 3(1), 8, 10(1) and 18

- Act: The Money Laundering, Terrorist Financing and Transfer of Funds (Information on the Payer) Regulations 2017 (S.I. 2017/692)
- Identifier: http://www.legislation.gov.uk/id/uksi/2017/692
- Text: https://www.legislation.gov.uk/uksi/2017/692/regulation/3/data.xml, https://www.legislation.gov.uk/uksi/2017/692/regulation/8/data.xml, https://www.legislation.gov.uk/uksi/2017/692/regulation/10/data.xml and https://www.legislation.gov.uk/uksi/2017/692/regulation/18/data.xml
- Publisher: The National Archives (legislation.gov.uk), latest revised text, point in time 2026-06-30 (dct:valid in all four files); extent E+W+S+N.I.
- Retrieved: 2026-12-11
- Licence: Open Government Licence v3.0 (contains public sector information licensed under the Open Government Licence v3.0)
- Reading: drafted clean-room for panformal by an AI agent, revised by Claude (an AI agent); written fresh for panformal from the public text, not yet reviewed by a person
- Exercises: a party hierarchy (credit and financial institutions under relevant persons), closed lists ('The persons listed ... are', 'means') against an open one ('including'), a term defined in another legal order and reached through a local definition, judgement-laden duties, 'unless' as a closed exception, and a prohibition on a supervisor

## Text

### regulation 3(1), “the capital requirements regulation”

“the capital requirements regulation” means Regulation (EU) No. 575/2013 of the European Parliament and of the Council of 26 June 2013 on prudential requirements for credit institutions and investment firms;

### regulation 8(1)

(1) Parts 1 to 6 , 7A and 8 to 11 apply to the persons (“relevant persons”) acting in the course of business carried on by them in the United Kingdom, who—

(a) are listed in paragraph (2); and

(b) do not come within the exclusions set out in regulation 15.

### regulation 8(2)

(2) The persons listed in this paragraph are—

(a) credit institutions;

(b) financial institutions;

(c) auditors, insolvency practitioners, external accountants and tax advisers;

(d) independent legal professionals;

(e) trust or company service providers;

(f) estate agents and letting agents;

(g) high value dealers;

(h) casinos;

(i) art market participants;

(j) cryptoasset exchange providers;

(k) custodian wallet providers.

### regulation 10(1)

(1) In these Regulations, “credit institution” means—

(a) a credit institution as defined in Article 4.1(1) of the capital requirements regulation; or

(b) a branch (as defined by Article 4.1(17) of that regulation) located in the United Kingdom of an institution falling within sub-paragraph (a) (or an equivalent institution whose head office is located in a third country) wherever the institution's head office is located,

when it accepts deposits or other repayable funds from the public or grants credits for its own account (within the meaning of the capital requirements regulation), or when it bids directly in auctions in accordance with the emission allowance auctioning regulation or the UK auctioning regulations on behalf of its clients.

### regulation 18(1)

(1) A relevant person must take appropriate steps to identify and assess the risks of money laundering and terrorist financing to which its business is subject.

### regulation 18(2)

(2) In carrying out the risk assessment required under paragraph (1), a relevant person must take into account—

(a) information made available to them by the supervisory authority under regulations 17(9) and 47, and

(b) risk factors including factors relating to—

(i) its customers;

(ii) the countries or geographic areas in which it operates;

(iii) its products or services;

(iv) its transactions; and

(v) its delivery channels.

### regulation 18(3)

(3) In deciding what steps are appropriate under paragraph (1), the relevant person must take into account the size and nature of its business.

### regulation 18(4)

(4) A relevant person must keep an up-to-date record in writing of all the steps it has taken under paragraph (1), unless its supervisory authority notifies it in writing that such a record is not required.

### regulation 18(5)

(5) A supervisory authority may not give the notification referred to in paragraph (4) unless it considers that the risks of money laundering and terrorist financing applicable to the sector in which the relevant person operates are clear and understood.

## Notes

- Regulation 8(1) has a space before the comma in "Parts 1 to 6 , 7A". It is in the published XML and is kept.
- Regulation 8 is a closed rule: regulation 8(2) says "The persons listed in this paragraph are", and the persons must also act in the course of UK business and fall outside the regulation 15 exclusions. Point (a) refers to the local definition of "credit institution" (`reg10-1`), which is also closed ("means").
- IR gap: the party hierarchy says that a credit institution is a relevant person, but only regulation 8 gives the conditions (UK business, no exclusion). A `parent` link cannot carry conditions, so the hierarchy is an approximation and the rule `reg8` holds the real test.
- Cross-act term: "credit institution" is defined by reference to Article 4.1(1) of "the capital requirements regulation", which regulation 3(1) names as Regulation (EU) No. 575/2013. The reading uses the identifier the publisher's own markup gives for that citation (legislation.gov.uk's copy of the regulation as it forms part of UK law), not the EU's ELI. Which text applies, and on which date, depends on the legal order (SPEC section 9). The reading does not resolve it.
- Regulation 18(2)(b) is an open list ("risk factors including factors relating to"). The five listed factors are required; a judgement atom stands for the others. The IR marks open and closed lists only for conditions, not for requirements, so the openness is carried in that atom's text.
- Regulation 18(3) is read as its own duty, which applies when the person decides what steps are "appropriate" under (1).
- "unless" in regulation 18(4) and (5) says when each rule does not apply, so `conditions_closed` is true for both. Regulation 18(5) is a prohibition on the supervisor whose exception is the supervisor's own view ("unless it considers"). That view is a fact about what the supervisor has concluded, not a standard someone else judges, so it is a `fact` atom, as the provider's view is in the AI Act Article 6(4) fixture (fixture review F-03).
- The XML records two effects not yet applied, to regulation 34A and Schedule 6; none of the quoted provisions is affected.
- The definitions of "financial institution" (regulation 10(2)) and "supervisory authority" (regulation 3(1)) are cited without a quote.
