import Panformal.Kernel
open Panformal

/-
Consumer Contracts (Information, Cancellation and Additional Charges) Regulations
2013, regulations 29 and 34. Paraphrased; no quotes yet.

Open question for regulation 34: does "delivery costs" cover a premium delivery
option the consumer picked? I keep both readings; the first is the one I'd go with.
-/

def ccr : Source where
  id := "http://www.legislation.gov.uk/uksi/2013/3134"
  title := some "The Consumer Contracts (Information, Cancellation and Additional Charges) Regulations 2013"

def consumer : Party := Party.mk "consumer" "consumer" none
def trader : Party := Party.mk "trader" "trader" none

def distanceContract : Cond := Cond.or [
  Cond.fact "the contract is a distance contract",
  Cond.fact "the contract is an off-premises contract"]

/-- The right to cancel. -/
def cancel : Statement where
  id := "reg29"
  kind := Kind.right
  bearer := some consumer
  counterparty := some trader
  action := "cancel the contract without giving any reason"
  conditions := some distanceContract
  timing := [{
    kind := TimeKind.period
    text := "the cancellation period"
    bound := some { value := 14, unit := TimeUnit.day }
    boundReason := none
  }]

def refundDeadline : TimeItem := {
  kind := .deadline
  text := "without undue delay, and in any event within 14 days"
  bound := some { value := 14, unit := .day }
  comparator := some .le
}

/-- Refund on cancellation, delivery costs included (the reading I prefer). -/
def refund : Statement where
  id := "reg34.r1"
  kind := .obligation
  bearer := some trader
  counterparty := some consumer
  action := "reimburse all payments received from the consumer, including delivery costs"
  conditions := some (.reference "the consumer has cancelled the contract" "reg29")
  timing := [refundDeadline]

/-- Narrower reading: only the cost of the least expensive standard delivery. -/
def refundStandardOnly : Statement :=
  { refund with
    id := "reg34.r2"
    action := "reimburse all payments, with delivery costs up to the least expensive standard delivery" }

def refundReadings : Ambiguous := { id := "reg34", readings := [
  ⟨"r1", true, "Do delivery costs include a premium delivery the consumer chose?",
    "yes: every delivery cost is reimbursed", refund⟩,
  ⟨"r2", false, "Do delivery costs include a premium delivery the consumer chose?",
    "no: only up to the least expensive standard delivery", refundStandardOnly⟩] }

theorem refund_waits_for_cancellation :
    refund.applies {} = .neither := by decide

example : refund.applies (({} : Inputs).reference "reg29" .true) = .true := by decide
