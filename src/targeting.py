"""Would choosing the email customer by customer beat sending one email to everyone?

One rule follows from what the emails advertise and is not fitted: the women's email for customers who bought only women's
items, the men's email for the others. The other two rules are learned and cross-fitted: customers are split into folds, and each fold gets the email chosen by a rule that was learned
on the other folds. This is repeated with new random folds, because a single split can favour either side by chance.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import KFold

from experiment import ARMS, CFG, CONTROL, MENS, WOMENS, Z, profit


def policy_value(d, choice):
    """Mean profit had `choice` been followed, using only customers whose random arm agrees with it.

    Also returns each customer's contribution, which gives the standard error of a difference between two policies.
    """
    share = d.arm.map(d.arm.value_counts(normalize=True))
    y = profit(d)
    weight = (d.arm == choice) / share
    value = (weight * y).sum() / weight.sum()
    return value, weight * (y - value)


def features(d):
    base = d[["recency", "history", "bought_mens", "bought_womens", "new_customer"]].astype(float)
    return base.assign(web=d.channel.ne("Phone"), phone=d.channel.ne("Web"),
                       urban=d.area.eq("Urban"), rural=d.area.eq("Rural")).astype(float)


def matched_rule(d):
    """Women's email for customers who bought only women's items, men's email for everyone else. Nothing is learned."""
    return pd.Series(np.where(d.past_category == "womens only", WOMENS, MENS), index=d.index)


def simple_rule(train):
    """The most profitable email for each past purchase category."""
    return train.assign(profit=profit(train)).pivot_table(index="past_category", columns="arm", values="profit").idxmax(axis=1)


def tree_rule(train, x_train, x_new, seed):
    """Predict profit under each arm with boosted trees and take the best."""
    predicted = {}
    for arm in ARMS:
        g = (train.arm == arm).to_numpy()
        model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.03, max_iter=150, min_samples_leaf=300, random_state=seed)
        predicted[arm] = model.fit(x_train[g], profit(train[g])).predict(x_new)
    return pd.DataFrame(predicted, index=x_new.index).idxmax(axis=1)


def cross_fit(d, folds=CFG["targeting"]["folds"], repeats=CFG["targeting"]["repeats"], seed=CFG["inference"]["seed"]):
    x = features(d)
    reference, ref_term = policy_value(d, pd.Series(MENS, index=d.index))
    names = ["Best email per past category", "Boosted trees"]
    runs = {name: [] for name in names}
    mens_for_all = []
    for r in range(repeats):
        choice = {name: pd.Series(index=d.index, dtype=object) for name in names}
        for learn, score in KFold(folds, shuffle=True, random_state=seed + r).split(d):
            train, new = d.iloc[learn], d.index[score]
            rule = simple_rule(train)
            mens_for_all.append(bool((rule == MENS).all()))
            choice[names[0]].loc[new] = d.past_category.loc[new].map(rule)
            choice[names[1]].loc[new] = tree_rule(train, x.iloc[learn], x.loc[new], seed + r)
        for name in names:
            value, term = policy_value(d, choice[name])
            runs[name].append([value - reference, (term - ref_term).std(ddof=1) / np.sqrt(len(d)), (choice[name] == MENS).mean()])
    rows = [["Men's email to everyone", reference, 0, 0, 0, 0, 1]]
    fixed = [("Women's email to everyone", pd.Series(WOMENS, index=d.index)), ("No email", pd.Series(CONTROL, index=d.index)),
             ("Email matched to past purchases", matched_rule(d))]
    for name, choice in fixed:
        value, term = policy_value(d, choice)
        gain, se = value - reference, (term - ref_term).std(ddof=1) / np.sqrt(len(d))
        rows.append([name, value, gain, se, gain - Z * se, gain + Z * se, (choice == MENS).mean()])
    for name in names:
        gain, se, share = np.array(runs[name]).T
        total = np.sqrt(np.mean(se ** 2 + (gain - gain.mean()) ** 2))  # sampling error plus the spread between repeats
        rows.append([name, reference + gain.mean(), gain.mean(), total, gain.mean() - Z * total, gain.mean() + Z * total, share.mean()])
    table = pd.DataFrame(rows, columns=["policy", "profit_per_customer", "vs_mens_everyone", "se", "low", "high", "share_getting_mens"])
    return table, {"rules_learned": len(mens_for_all), "simple_rule_picks_mens_for_everyone": sum(mens_for_all)}
