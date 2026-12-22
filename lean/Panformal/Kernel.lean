/-!
# Panformal.Kernel

A small library that panformal's Lean writer builds on. A generated file holds one
reading of a legal text as data: parties, terms and statements with their conditions,
timing and relations. This kernel gives that data its types and one evaluation
function, `Statement.applies`.

It is a model of a reading. Nothing here proves anything about the law.

Values are four-valued (Belnap and Dunn): `true`, `false`, `neither` (no information:
a fact not supplied, a judgement not yet made) and `both` (conflicting information).
-/

namespace Panformal

/-! ## Belnap values -/

/-- The four Belnap–Dunn values. -/
inductive Belnap where
  | true
  | false
  | neither
  | both
  deriving DecidableEq, Repr, Inhabited

namespace Belnap

/-- Every value, so that `decide` can check statements about all of them. -/
def all : List Belnap := [.true, .false, .neither, .both]

theorem mem_all (a : Belnap) : a ∈ all := by
  cases a <;> decide

instance (p : Belnap → Prop) [DecidablePred p] : Decidable (∀ a, p a) :=
  decidable_of_iff (∀ a ∈ all, p a) ⟨fun h a => h a (mem_all a), fun h a _ => h a⟩

/-- Is there evidence that it holds? -/
def toldTrue (a : Belnap) : Bool := a == .true || a == .both

/-- Is there evidence that it does not hold? -/
def toldFalse (a : Belnap) : Bool := a == .false || a == .both

/-- The value with the given evidence for and against. -/
def ofTold (yes no : Bool) : Belnap :=
  if yes then (if no then .both else .true) else (if no then .false else .neither)

/-- Negation swaps the evidence for and against. -/
def not (a : Belnap) : Belnap := ofTold a.toldFalse a.toldTrue

/-- Conjunction: the meet in the truth order. -/
def and (a b : Belnap) : Belnap :=
  ofTold (a.toldTrue && b.toldTrue) (a.toldFalse || b.toldFalse)

/-- Disjunction: the join in the truth order. -/
def or (a b : Belnap) : Belnap :=
  ofTold (a.toldTrue || b.toldTrue) (a.toldFalse && b.toldFalse)

/-- Exclusive disjunction ("exactly one holds") over a list of Belnap values.

There is evidence that it holds when one value is told true and every other value is
told false; there is evidence that it does not hold when all values are told false or at
least two values are told true. On the three Kleene values (`true`, `false`, `neither`)
this is exact Kleene exclusive OR. -/
def xorList (vs : List Belnap) : Belnap :=
  let rec go : List Belnap → Bool × Bool × Bool × Bool
    | [] => (Bool.true, Bool.false, Bool.false, Bool.false)
    | v :: rest =>
      let (allF, oneT, anyT, twoT) := go rest
      let t := v.toldTrue
      let f := v.toldFalse
      (f && allF, (t && allF) || (f && oneT), t || anyT, (t && anyT) || twoT)
  let (allF, oneT, _, twoT) := go vs
  ofTold oneT (allF || twoT)

/-- Binary exclusive disjunction. -/
def xor (a b : Belnap) : Belnap := xorList [a, b]

/-- Combining two sources of information: the join in the knowledge order. -/
def join (a b : Belnap) : Belnap :=
  ofTold (a.toldTrue || b.toldTrue) (a.toldFalse || b.toldFalse)

/-- What a sufficient-only condition says: its evidence for, never against. -/
def sufficient (a : Belnap) : Belnap := ofTold a.toldTrue Bool.false

/-- `a` within the scope `s`: evidence for or against `a` counts only where there is
evidence that the scope holds. Outside the scope, or where it is unknown, nothing is
said. -/
def within (s a : Belnap) : Belnap := ofTold (s.toldTrue && a.toldTrue) (s.toldTrue && a.toldFalse)

theorem not_not : ∀ a : Belnap, a.not.not = a := by decide

theorem not_and : ∀ a b : Belnap, (a.and b).not = a.not.or b.not := by decide

theorem not_or : ∀ a b : Belnap, (a.or b).not = a.not.and b.not := by decide

theorem neither_join : ∀ a : Belnap, join .neither a = a ∧ join a .neither = a := by decide

theorem true_and : ∀ a : Belnap, Belnap.and .true a = a := by decide

theorem false_or : ∀ a : Belnap, Belnap.or .false a = a := by decide

theorem xor_comm : ∀ a b : Belnap, Belnap.xor a b = Belnap.xor b a := by decide

theorem xor_false : ∀ a : Belnap, Belnap.xor .false a = a := by decide

theorem xor_true : ∀ a : Belnap, Belnap.xor .true a = a.not := by decide

theorem xorList_nil : Belnap.xorList [] = .false := rfl

theorem xorList_singleton : ∀ a : Belnap, Belnap.xorList [a] = a := by decide

theorem sufficient_ne_false : ∀ a : Belnap, a.sufficient ≠ .false := by decide

theorem within_true : ∀ a : Belnap, within .true a = a := by decide

theorem within_outside : ∀ a : Belnap, within .false a = .neither ∧ within .neither a = .neither := by
  decide

theorem within_sufficient : ∀ s a : Belnap, (within s a).sufficient = (s.and a).sufficient := by
  decide

end Belnap

/-! ## Inputs

Facts, judgements and the outcomes of other provisions are inputs. A person supplies
them; the kernel never guesses one. Anything not supplied is `neither`.
-/

/-- Values supplied for some keys; every other key is `neither`. -/
abbrev Assignment := String → Belnap

/-- Nothing supplied. -/
def Assignment.unset : Assignment := fun _ => .neither

/-- Supply `value` for `key`. -/
def Assignment.set (v : Assignment) (key : String) (value : Belnap) : Assignment :=
  fun k => if k = key then value else v k

/-- How a statement ended. `performed`: its action was done. `expired`: its time ran out
and the action was not done. `breached`: the duty was broken. -/
inductive Outcome where
  | performed | expired | breached
  deriving DecidableEq, Repr

/-- What a person supplies. Facts and judgements are keyed by the condition's words,
references by the provision they name, and outcomes by the way the provision they name
ended. One outcome says nothing about another, or about whether the provision holds. -/
structure Inputs where
  facts : Assignment := Assignment.unset
  judgements : Assignment := Assignment.unset
  references : Assignment := Assignment.unset
  outcomes : Outcome → Assignment := fun _ => Assignment.unset

def Inputs.fact (i : Inputs) (text : String) (value : Belnap) : Inputs :=
  { i with facts := i.facts.set text value }

def Inputs.judge (i : Inputs) (text : String) (value : Belnap) : Inputs :=
  { i with judgements := i.judgements.set text value }

def Inputs.reference (i : Inputs) (ref : String) (value : Belnap) : Inputs :=
  { i with references := i.references.set ref value }

def Inputs.outcome (i : Inputs) (ref : String) (how : Outcome) (value : Belnap) : Inputs :=
  { i with outcomes := fun o => if o = how then (i.outcomes o).set ref value else i.outcomes o }

/-! ## Provenance -/

/-- Where a part of the reading comes from: the source's IRI (`none` means the document's
own source), a citation, the exact quoted words, and the words just before them when the
quote occurs more than once in its provision. -/
structure SourceLink where
  source : Option String := none
  ref : Option String := none
  quote : Option String := none
  quotePrefix : Option String := none
  deriving DecidableEq, Repr

/-! ## Condition trees -/

/-- A condition tree. Atoms are facts, judgements (open-textured standards a person
decides), references to another provision and the way another provision ended. An atom may carry its provenance with
`sourced`. -/
inductive Cond where
  | fact (text : String)
  | judgement (text : String)
  | reference (text : String) (ref : String)
  | outcome (text : String) (ref : String) (how : Outcome)
  | sourced (link : SourceLink) (atom : Cond)
  | and (children : List Cond)
  | or (children : List Cond)
  | xor (children : List Cond)
  | not (child : Cond)
  deriving Repr, Inhabited

mutual
/-- Evaluate a condition tree on the inputs, in four values. -/
def Cond.eval (i : Inputs) : Cond → Belnap
  | .fact text => i.facts text
  | .judgement text => i.judgements text
  | .reference _ ref => i.references ref
  | .outcome _ ref how => i.outcomes how ref
  | .sourced _ c => c.eval i
  | .and cs => Cond.evalAll i cs
  | .or cs => Cond.evalAny i cs
  | .xor cs => Belnap.xorList (Cond.evalList i cs)
  | .not c => (c.eval i).not

def Cond.evalAll (i : Inputs) : List Cond → Belnap
  | [] => .true
  | c :: cs => (c.eval i).and (Cond.evalAll i cs)

def Cond.evalAny (i : Inputs) : List Cond → Belnap
  | [] => .false
  | c :: cs => (c.eval i).or (Cond.evalAny i cs)

def Cond.evalList (i : Inputs) : List Cond → List Belnap
  | [] => []
  | c :: cs => c.eval i :: Cond.evalList i cs
end

theorem Cond.judgement_unset (text : String) : (Cond.judgement text).eval {} = .neither := rfl

/-- Supplying one outcome leaves every other outcome as it was. -/
theorem Cond.outcome_independent (i : Inputs) (text ref : String) (a b : Outcome) (v : Belnap)
    (h : b ≠ a) : (Cond.outcome text ref b).eval (i.outcome ref a v) =
      (Cond.outcome text ref b).eval i := by
  simp [Cond.eval, Inputs.outcome, h]

theorem Cond.eval_sourced (i : Inputs) (link : SourceLink) (c : Cond) :
    (Cond.sourced link c).eval i = c.eval i := rfl

/-! ## Parties and terms -/

/-- A role the rules bind. A party may be a kind of another party, and may carry where
it is defined with `sourced`. -/
inductive Party where
  | mk (id : String) (label : String) (parent : Option Party)
  | sourced (party : Party) (source : SourceLink)
  deriving Repr, Inhabited

def Party.id : Party → String
  | .mk id _ _ => id
  | .sourced p _ => p.id

def Party.label : Party → String
  | .mk _ label _ => label
  | .sourced p _ => p.label

def Party.parent : Party → Option Party
  | .mk _ _ parent => parent
  | .sourced p _ => p.parent

def Party.source : Party → Option SourceLink
  | .mk _ _ _ => none
  | .sourced _ s => some s

/-- `p.isA q` when `p` is `q` or one of its descendants in the hierarchy. -/
def Party.isA : Party → Party → Bool
  | .sourced p _, q => p.isA q
  | .mk id _ parent, q => id == q.id || match parent with
    | some r => r.isA q
    | none => Bool.false

theorem Party.isA_sourced_left (p q : Party) (s : SourceLink) :
    (Party.sourced p s).isA q = p.isA q := rfl

theorem Party.isA_sourced_right : ∀ (p q : Party) (s : SourceLink),
    p.isA (Party.sourced q s) = p.isA q
  | .mk _ _ none, _, _ => rfl
  | .mk _ _ (some r), q, s => by
    simp only [Party.isA, Party.id, Party.isA_sourced_right r q s]
  | .sourced inner _, q, s => Party.isA_sourced_right inner q s

/-- A defined term. -/
structure Term where
  id : String
  term : String
  definedBy : Option SourceLink := none
  source : Option SourceLink := none
  deriving Repr

/-- What the rules read. -/
structure Source where
  id : String
  title : Option String := none
  version : Option String := none
  language : Option String := none
  deriving Repr

/-! ## Timing, as data

The kernel records time limits exactly but does not compute with them.
-/

inductive TimeKind where
  | deadline | standard | period | recurring | fromDate | until
  deriving DecidableEq, Repr

inductive TimeUnit where
  | hour | day | workingDay | week | month | year
  deriving DecidableEq, Repr

inductive Comparator where
  | le | lt | ge | gt
  deriving DecidableEq, Repr

/-- How a period is counted. -/
inductive Convention where
  | eu1182_71
  | ukInterpretationAct1978
  deriving DecidableEq, Repr

/-- An exact decimal: `digits / 10 ^ places`. -/
structure Decimal where
  digits : Nat
  places : Nat := 0
  deriving DecidableEq, Repr

instance : OfNat Decimal n := ⟨⟨n, 0⟩⟩

structure Bound where
  value : Decimal
  unit : TimeUnit
  deriving Repr

structure Date where
  year : Nat
  month : Nat
  day : Nat
  deriving DecidableEq, Repr

/-- Which of several events a period runs from. -/
inductive Pick where
  | latest | earliest
  deriving Repr, DecidableEq

/-- A period that runs from the latest, or the earliest, of several events. The kernel
holds it as data and works out no date. -/
structure Beginnings where
  pick : Pick
  events : List String
  deriving Repr, DecidableEq

structure TimeItem where
  kind : TimeKind
  text : String
  bound : Option Bound := none
  boundReason : Option String := none
  comparator : Option Comparator := none
  runsFrom : Option String := none
  beginnings : Option Beginnings := none
  convention : Option Convention := none
  qualifier : Option String := none
  date : Option Date := none
  source : Option SourceLink := none
  deriving Repr

/-! ## Statements -/

inductive Kind where
  | obligation | prohibition | permission | right | constitutive
  deriving DecidableEq, Repr

inductive RelationType where
  | overrides | reparation
  deriving DecidableEq, Repr

/-- Whether the words state the relation, or the reading's author inferred it. -/
inductive Basis where
  | text | inferred
  deriving DecidableEq, Repr

/-- A relation to another statement, by id, or to something outside, by URI. The
kernel records relations; it does not resolve conflicts between statements. -/
structure Relation where
  type : RelationType
  target : String
  basis : Basis
  source : Option SourceLink := none
  deriving Repr

/-- Whether the contrary of what the law presumes can be proved: the text says so, the
text rules it out, or the text does not say. -/
inductive PresumptionKind where
  | rebuttable | conclusive | unstated
  deriving Repr, DecidableEq

/-- What a statement establishes is presumed, not proved. `burden` is who must prove the
contrary, where the text names one. It does not change whether the statement applies. -/
structure Presumption where
  kind : PresumptionKind
  burden : Option Party := none
  source : Option SourceLink := none
  deriving Repr

structure Statement where
  id : String
  description : Option String := none
  kind : Kind
  asDrafted : Option String := none
  presumption : Option Presumption := none
  bearer : Option Party
  counterparty : Option Party := none
  action : String
  actionSource : Option SourceLink := none
  object : Option String := none
  objectSource : Option SourceLink := none
  /-- The scope the statement speaks to. Always open: outside it the statement says
  nothing, even when its conditions are closed. -/
  scope : Option Cond := none
  conditions : Option Cond := none
  /-- The conditions are necessary as well as sufficient ("only if", "means"), within
  the scope. -/
  conditionsClosed : Bool := Bool.false
  requirements : Option Cond := none
  timing : List TimeItem := []
  relations : List Relation := []
  source : Option SourceLink := none
  jurisdiction : Option String := none
  deriving Repr

/-- The value of an optional tree: none is `true`. -/
def Cond.evalOpt (i : Inputs) : Option Cond → Belnap
  | none => .true
  | some c => c.eval i

/-- Whether the statement applies, given the inputs.

Its scope and its conditions must both hold. With neither it applies. Closed conditions
decide it both ways, but only within the scope: where the scope fails or is unknown the
answer is `neither`. Open conditions are sufficient only: when they fail, the statement
may still apply for a reason the text does not list, so the answer is `neither`, not
`false`. -/
def Statement.applies (s : Statement) (i : Inputs) : Belnap :=
  let v := Belnap.within (Cond.evalOpt i s.scope) (Cond.evalOpt i s.conditions)
  if s.conditionsClosed then v else v.sufficient

theorem Statement.applies_closed_false (s : Statement) (i : Inputs) (c : Cond)
    (h : s.conditions = some c) (closed : s.conditionsClosed = Bool.true)
    (inScope : Cond.evalOpt i s.scope = .true)
    (fails : c.eval i = .false) : s.applies i = .false := by
  unfold Statement.applies
  rw [inScope, closed]
  simp only [Cond.evalOpt, h, fails]
  decide

theorem Statement.applies_outside_scope (s : Statement) (i : Inputs)
    (outside : Cond.evalOpt i s.scope = .false ∨ Cond.evalOpt i s.scope = .neither) :
    s.applies i = .neither := by
  unfold Statement.applies
  rcases outside with h | h <;> rw [h] <;> cases Cond.evalOpt i s.conditions <;>
    cases s.conditionsClosed <;> decide

theorem Statement.applies_open_ne_false (s : Statement) (i : Inputs)
    (open_ : s.conditionsClosed = Bool.false) : s.applies i ≠ .false := by
  simp only [Statement.applies, open_]
  exact Belnap.sufficient_ne_false _

/-! ## Alternative readings and documents -/

/-- One reading of an ambiguous statement. -/
structure Reading where
  id : String
  primary : Bool
  question : String
  answer : String
  statement : Statement
  deriving Repr

/-- A statement with alternative readings; exactly one is primary. -/
structure Ambiguous where
  id : String
  readings : List Reading
  source : Option SourceLink := none
  jurisdiction : Option String := none
  deriving Repr

def Ambiguous.primary (a : Ambiguous) : Option Statement :=
  (a.readings.find? (·.primary)).map (·.statement)

/-- A statement of the document: plain, or with alternative readings. -/
inductive Norm where
  | single (s : Statement)
  | ambiguous (a : Ambiguous)
  deriving Repr

/-- Whether a norm applies: an ambiguous one is evaluated on its primary reading. -/
def Norm.applies (n : Norm) (i : Inputs) : Belnap :=
  match n with
  | .single s => s.applies i
  | .ambiguous a => match a.primary with
    | some s => s.applies i
    | none => .neither

structure Document where
  base : Option String := none
  source : Source
  parties : List Party := []
  terms : List Term := []
  norms : List Norm := []
  deriving Repr

end Panformal
