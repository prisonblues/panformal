import Panformal.Kernel

/-!
Tenancy deposits: Housing Act 2004, section 213 (subsections 3, 5, 6 and 7).

My reading, as data on Panformal.Kernel: the landlord's two 30-day duties, and the
ban on deposits that are not money.
-/

open Panformal

namespace TenancyDeposits

def housingAct : Source := { id := "http://www.legislation.gov.uk/ukpga/2004/34",
                             title := "Housing Act 2004", language := "en" }

def landlord : Party := .mk "landlord" "landlord" none
def tenant : Party := .mk "tenant" "tenant" none

-- Both duties start when the deposit arrives.
def depositReceived : Cond :=
  /- section 213(3): "Where a landlord receives a tenancy deposit" -/
  .fact "the landlord has received a tenancy deposit for an assured tenancy"

/-- The deposit has to go into an authorised scheme within 30 days.

section 213(3): "the initial requirements of an authorised scheme must be complied with by the landlord in relation to the deposit" -/
def protectDeposit : Statement := {
  id := "s213-3", kind := .obligation, bearer := landlord,
  /- section 213(3): "the initial requirements of an authorised scheme must be complied with by the landlord" -/
  action := "comply with the initial requirements of an authorised scheme",
  object := "the deposit",
  conditions := depositReceived,
  timing := [
    /- section 213(3): "within the period of 30 days beginning with the date on which it is received" -/
    { kind := .deadline, text := "within 30 days of receiving the deposit",
      bound := some { value := 30, unit := .day }, comparator := some .le,
      runsFrom := "the date on which the deposit is received" }]
}

/-- The prescribed information, also within 30 days.

section 213(5): "A landlord who has received such a tenancy deposit must give the tenant and any relevant person such information" -/
def giveInformation : Statement := {
  id := "s213-5", kind := .obligation, bearer := landlord, counterparty := tenant,
  action := "give the prescribed information about the scheme and the deposit",
  conditions := depositReceived,
  requirements := some (.or [
    .fact "the information is in the prescribed form",
    /- section 213(6)(a): "in a form substantially to the same effect" -/
    .judgement "the information is in a form substantially to the same effect"]),
  timing := [
    /- section 213(6)(b): "within the period of 30 days beginning with the date on which the deposit is received by the landlord" -/
    { kind := .deadline, text := "within 30 days of receiving the deposit",
      bound := some ⟨30, .day⟩, runsFrom := "the date on which the deposit is received" }]
}

/-- Nobody may take a deposit in a form other than money.

section 213(7): "require a deposit which consists of property other than money" -/
def moneyOnly : Statement := {
  id := "s213-7", kind := .prohibition, bearer := none,
  action := "require a deposit which consists of property other than money"
}

def document : Document := {
  source := housingAct,
  parties := [landlord, tenant],
  norms := [.single protectDeposit, .single giveInformation, .single moneyOnly]
}

-- Quick checks while writing.
example : protectDeposit.applies {} = .neither := by decide
example : document.norms.length = 3 := by decide

end TenancyDeposits
